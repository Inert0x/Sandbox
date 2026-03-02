"""
Plugin loader for Python and JavaScript plugins.
"""

from __future__ import annotations

import importlib.util
import json
import queue
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

from pydantic import BaseModel

from .kernel import CapabilityHandle, SandboxKernel
from .models import MCPActionSchema, PluginManifest


def _to_jsonable(value: Any) -> Any:
    """Convert nested pydantic models to JSON-serializable objects."""
    if isinstance(value, BaseModel):
        return value.model_dump()
    if isinstance(value, dict):
        return {k: _to_jsonable(v) for k, v in value.items()}
    if isinstance(value, (list, tuple, set)):
        return [_to_jsonable(v) for v in value]
    return value


class PluginDescriptor:
    """In-memory descriptor for a loaded plugin."""

    def __init__(self, manifest: PluginManifest):
        self.id = manifest.id
        self.name = manifest.name
        self.version = manifest.version
        self.description = manifest.description

        self._instance: Any = None
        self._process: Optional[subprocess.Popen[str]] = None
        self._is_js = False
        self._handle: Optional[CapabilityHandle] = None
        self._actions: List[MCPActionSchema] = []

        self._message_queue: "queue.Queue[dict]" = queue.Queue()
        self._command_lock = threading.Lock()
        self._next_command_id = 1
        self._runtime_path: Optional[Path] = None

    def get_mcp_actions(self) -> List[MCPActionSchema]:
        return self._actions


class PluginLoader:
    """Load/unload plugins and dispatch actions."""

    def __init__(self, kernel: SandboxKernel):
        self._kernel = kernel
        self._plugins: Dict[str, PluginDescriptor] = {}

    def load(self, folder_path: str) -> str:
        folder = Path(folder_path)
        manifest_path = folder / "plugin.json"

        if not manifest_path.exists():
            raise FileNotFoundError(f"Cannot load plugin.json from {folder_path}")

        with open(manifest_path, "r", encoding="utf-8") as f:
            manifest = PluginManifest(**json.load(f))

        if manifest.id in self._plugins:
            raise ValueError(f'Plugin "{manifest.id}" is already loaded')

        entry_path = folder / manifest.entry
        if not entry_path.exists():
            raise FileNotFoundError(f"Plugin entry file not found: {entry_path}")

        descriptor = PluginDescriptor(manifest)

        if manifest.entry.endswith(".py"):
            self._load_python_plugin(descriptor, entry_path)
        elif manifest.entry.endswith(".js"):
            self._load_js_plugin(descriptor, entry_path, folder)
        else:
            raise ValueError(f"Unsupported plugin entry type: {manifest.entry}")

        self._plugins[manifest.id] = descriptor
        self._kernel._emit("kernel:plugin_loaded", {"plugin_id": manifest.id})
        return manifest.id

    def _load_python_plugin(self, descriptor: PluginDescriptor, entry_path: Path) -> None:
        spec = importlib.util.spec_from_file_location(f"sandbox_plugin_{descriptor.id}", entry_path)
        if not spec or not spec.loader:
            raise ImportError(f"Cannot load Python module: {entry_path}")

        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)

        plugin_class = getattr(module, "Plugin", None)
        if plugin_class:
            instance = plugin_class()
        else:
            instance = getattr(module, "default", module)

        if not hasattr(instance, "on_load") or not hasattr(instance, "on_action"):
            raise ValueError(f'Plugin "{descriptor.id}" missing required methods (on_load, on_action)')

        descriptor._instance = instance
        descriptor._is_js = False
        descriptor._handle = self._kernel.make_handle(descriptor.id)
        instance.on_load(descriptor._handle)

        if hasattr(instance, "get_mcp_actions"):
            actions_data = instance.get_mcp_actions() or []
            descriptor._actions = [self._normalize_action_schema(a) for a in actions_data]

    def _load_js_plugin(self, descriptor: PluginDescriptor, entry_path: Path, folder: Path) -> None:
        descriptor._is_js = True
        descriptor._handle = self._kernel.make_handle(descriptor.id)

        runtime_path = self._write_js_runtime()
        descriptor._runtime_path = runtime_path

        process = subprocess.Popen(
            ["node", str(runtime_path), str(entry_path.resolve())],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            cwd=str(folder),
            text=True,
            encoding="utf-8",
            errors="replace",
            bufsize=1,
        )
        descriptor._process = process

        threading.Thread(target=self._read_js_stdout, args=(descriptor,), daemon=True).start()
        threading.Thread(target=self._read_js_stderr, args=(descriptor,), daemon=True).start()

        try:
            self._wait_for_js_ready(descriptor, timeout=5.0)
            self._send_js_command_sync(
                descriptor,
                {"type": "onLoad", "plugin_id": descriptor.id},
                timeout=10.0,
            )
            actions = self._send_js_command_sync(
                descriptor,
                {"type": "getMCPActions"},
                timeout=5.0,
            ) or []
            descriptor._actions = [self._normalize_action_schema(a) for a in actions]
        except Exception:
            self._terminate_js_process(descriptor)
            self._cleanup_runtime_file(descriptor)
            raise

    def _write_js_runtime(self) -> Path:
        runtime_code = self._get_js_runtime_code()
        with tempfile.NamedTemporaryFile("w", suffix=".mjs", delete=False, encoding="utf-8") as f:
            f.write(runtime_code)
            return Path(f.name)

    def _read_js_stdout(self, descriptor: PluginDescriptor) -> None:
        process = descriptor._process
        if not process or not process.stdout:
            return

        for line in iter(process.stdout.readline, ""):
            text = line.strip()
            if not text:
                continue
            try:
                msg = json.loads(text)
            except json.JSONDecodeError:
                continue
            descriptor._message_queue.put(msg)

    def _read_js_stderr(self, descriptor: PluginDescriptor) -> None:
        process = descriptor._process
        if not process or not process.stderr:
            return

        for line in iter(process.stderr.readline, ""):
            text = line.strip()
            if text:
                print(f"[Plugin:{descriptor.id}] {text}", file=sys.stderr)

    def _wait_for_js_ready(self, descriptor: PluginDescriptor, timeout: float) -> None:
        deadline = time.time() + timeout
        while time.time() < deadline:
            remaining = deadline - time.time()
            try:
                msg = self._next_js_message(descriptor, remaining)
            except queue.Empty:
                continue
            if msg.get("type") == "ready":
                return
            if msg.get("type") == "fatal":
                raise RuntimeError(msg.get("error", "JS runtime failed to start"))
        raise TimeoutError(f'JS plugin "{descriptor.id}" did not send ready signal')

    def _next_js_message(self, descriptor: PluginDescriptor, timeout: float) -> dict:
        process = descriptor._process
        try:
            return descriptor._message_queue.get(timeout=max(timeout, 0.01))
        except queue.Empty as e:
            if process and process.poll() is not None:
                raise RuntimeError(
                    f'JS plugin "{descriptor.id}" process exited with code {process.returncode}'
                ) from e
            raise

    def _send_js_command(self, descriptor: PluginDescriptor, command: dict) -> None:
        process = descriptor._process
        if not process or not process.stdin:
            raise RuntimeError(f'JS plugin "{descriptor.id}" process is not available')
        if process.poll() is not None:
            raise RuntimeError(
                f'JS plugin "{descriptor.id}" process exited with code {process.returncode}'
            )

        payload = json.dumps(command, ensure_ascii=False)
        try:
            process.stdin.write(payload + "\n")
            process.stdin.flush()
        except OSError as e:
            raise RuntimeError(f'Failed to send command to JS plugin "{descriptor.id}": {e}') from e

    def _send_js_command_sync(self, descriptor: PluginDescriptor, command: dict, timeout: float = 5.0) -> Any:
        with descriptor._command_lock:
            command_id = descriptor._next_command_id
            descriptor._next_command_id += 1

            command_payload = dict(command)
            command_payload["id"] = command_id
            self._send_js_command(descriptor, command_payload)

            deadline = time.time() + timeout
            while True:
                remaining = deadline - time.time()
                if remaining <= 0:
                    raise TimeoutError(
                        f'JS plugin "{descriptor.id}" command "{command.get("type")}" timed out'
                    )

                try:
                    msg = self._next_js_message(descriptor, remaining)
                except queue.Empty as e:
                    raise TimeoutError(
                        f'JS plugin "{descriptor.id}" command "{command.get("type")}" timed out'
                    ) from e
                msg_type = msg.get("type")

                if msg_type == "handleCallSync":
                    self._handle_js_sync_handle_call(descriptor, msg)
                    continue

                if msg_type == "fatal":
                    raise RuntimeError(msg.get("error", "JS runtime crashed"))

                if msg_type == "response" and msg.get("id") == command_id:
                    if msg.get("error"):
                        raise RuntimeError(msg["error"])
                    return msg.get("result")

    def _handle_js_sync_handle_call(self, descriptor: PluginDescriptor, msg: dict) -> None:
        call_id = msg.get("id")
        method = msg.get("method")
        args = msg.get("args", [])

        try:
            result = self._execute_handle_call(descriptor, method, args)
            self._send_js_command(
                descriptor,
                {
                    "type": "handleResult",
                    "id": call_id,
                    "result": _to_jsonable(result),
                },
            )
        except Exception as e:
            self._send_js_command(
                descriptor,
                {
                    "type": "handleResult",
                    "id": call_id,
                    "error": str(e),
                },
            )

    def _execute_handle_call(self, descriptor: PluginDescriptor, method: str, args: list) -> Any:
        handle = descriptor._handle
        if not handle:
            raise RuntimeError(f'Plugin "{descriptor.id}" handle is not initialized')

        method_map = {
            "requestPermission": handle.request_permission,
            "registerFrame": handle.register_frame,
            "getFrame": handle.get_frame,
            "createObject": handle.create_object,
            "getObject": handle.get_object,
            "queryObjects": handle.query_objects,
            "updateObject": handle.update_object,
            "destroyObject": handle.destroy_object,
            "registerEnvVar": handle.register_envvar,
            "getEnvVar": handle.get_envvar,
            "setEnvVar": handle.set_envvar,
            "registerRenderer": handle.register_renderer,
            "update": handle.update,
            "emit": handle.emit,
        }

        func = method_map.get(method)
        if not func:
            raise ValueError(f'Unsupported handle method for JS plugin: "{method}"')
        return func(*args)

    def _normalize_action_schema(self, action: Any) -> MCPActionSchema:
        if isinstance(action, MCPActionSchema):
            return action
        if isinstance(action, BaseModel):
            return MCPActionSchema(**action.model_dump())
        if isinstance(action, dict):
            return MCPActionSchema(**action)
        raise TypeError(f"Unsupported action schema type: {type(action).__name__}")

    def unload(self, plugin_id: str) -> None:
        if plugin_id not in self._plugins:
            raise ValueError(f'Plugin "{plugin_id}" is not loaded')

        descriptor = self._plugins[plugin_id]

        if descriptor._is_js:
            self._terminate_js_process(descriptor)
            self._cleanup_runtime_file(descriptor)

        self._kernel.unload_plugin(plugin_id)
        del self._plugins[plugin_id]

    def _terminate_js_process(self, descriptor: PluginDescriptor) -> None:
        process = descriptor._process
        if not process:
            return

        try:
            if process.stdin:
                process.stdin.close()
        except OSError:
            pass

        if process.poll() is None:
            process.terminate()
            try:
                process.wait(timeout=2)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait(timeout=2)

        descriptor._process = None

    def _cleanup_runtime_file(self, descriptor: PluginDescriptor) -> None:
        runtime_path = descriptor._runtime_path
        if not runtime_path:
            return
        try:
            runtime_path.unlink(missing_ok=True)
        except OSError:
            pass
        descriptor._runtime_path = None

    def dispatch(self, plugin_id: str, action_name: str, params: dict) -> dict:
        if plugin_id not in self._plugins:
            return {"ok": False, "error": f'Plugin "{plugin_id}" is not loaded'}

        descriptor = self._plugins[plugin_id]
        params = params or {}

        try:
            if descriptor._is_js:
                return self._dispatch_js(descriptor, action_name, params)
            result = descriptor._instance.on_action(
                descriptor._handle,
                {"name": action_name, "params": params},
            )
            return result if result is not None else {"ok": True}
        except Exception as e:
            return {"ok": False, "error": str(e)}

    def _dispatch_js(self, descriptor: PluginDescriptor, action_name: str, params: dict) -> dict:
        result = self._send_js_command_sync(
            descriptor,
            {
                "type": "onAction",
                "action": action_name,
                "params": params,
            },
            timeout=10.0,
        )
        if isinstance(result, dict):
            return result
        return {"ok": True, "result": result}

    def get_loaded(self) -> List[PluginDescriptor]:
        return list(self._plugins.values())

    def is_loaded(self, plugin_id: str) -> bool:
        return plugin_id in self._plugins

    def _get_js_runtime_code(self) -> str:
        return r"""
import fs from "fs";
import { pathToFileURL } from "url";

const pluginPath = process.argv[2];
let plugin = null;
let handle = null;
let handleCallId = 0;

function writeMessage(message) {
  process.stdout.write(`${JSON.stringify(message)}\n`);
}

function readLineSync() {
  const bytes = [];
  const buf = Buffer.alloc(1);
  while (true) {
    const read = fs.readSync(0, buf, 0, 1, null);
    if (read === 0) {
      if (bytes.length === 0) {
        return null;
      }
      break;
    }
    if (buf[0] === 10) {
      break;
    }
    if (buf[0] !== 13) {
      bytes.push(buf[0]);
    }
  }
  return Buffer.from(bytes).toString("utf8");
}

function readMessageSync() {
  while (true) {
    const line = readLineSync();
    if (line === null) {
      return null;
    }
    if (!line.trim()) {
      continue;
    }
    return JSON.parse(line);
  }
}

function callHandleSync(method, args) {
  const id = ++handleCallId;
  writeMessage({ type: "handleCallSync", id, method, args });

  while (true) {
    const msg = readMessageSync();
    if (msg === null) {
      throw new Error("stdin closed while waiting for handle call result");
    }
    if (msg.type === "handleResult" && msg.id === id) {
      if (msg.error) {
        throw new Error(msg.error);
      }
      return msg.result;
    }
  }
}

function createHandle(pluginId) {
  return {
    pluginId,
    requestPermission(grant) {
      callHandleSync("requestPermission", [grant]);
    },
    registerFrame(frame) {
      return callHandleSync("registerFrame", [frame]);
    },
    getFrame(frameId) {
      return callHandleSync("getFrame", [frameId]);
    },
    createObject(obj) {
      return callHandleSync("createObject", [obj]);
    },
    getObject(objectId) {
      return callHandleSync("getObject", [objectId]);
    },
    queryObjects(query) {
      return callHandleSync("queryObjects", [query || {}]);
    },
    updateObject(objectId, patch) {
      return callHandleSync("updateObject", [objectId, patch]);
    },
    destroyObject(objectId) {
      callHandleSync("destroyObject", [objectId]);
    },
    registerEnvVar(descriptor) {
      callHandleSync("registerEnvVar", [descriptor]);
    },
    getEnvVar(key) {
      return callHandleSync("getEnvVar", [key]);
    },
    setEnvVar(key, value) {
      callHandleSync("setEnvVar", [key, value]);
    },
    registerRenderer(descriptor) {
      return callHandleSync("registerRenderer", [descriptor]);
    },
    update(renderToken, html) {
      callHandleSync("update", [renderToken, html]);
    },
    emit(eventName, data) {
      callHandleSync("emit", [eventName, data]);
    },
    on() {
      throw new Error("handle.on is not supported in JavaScript runtime yet");
    },
  };
}

async function ensurePluginLoaded() {
  if (plugin) {
    return;
  }
  const module = await import(pathToFileURL(pluginPath).href);
  plugin = module.default ?? module;
}

function sendResponse(id, result) {
  writeMessage({ type: "response", id, result });
}

function sendError(id, error) {
  writeMessage({ type: "response", id, error: error?.message ?? String(error) });
}

async function handleCommand(msg) {
  const id = msg.id;
  try {
    switch (msg.type) {
      case "onLoad":
        await ensurePluginLoaded();
        handle = createHandle(msg.plugin_id);
        if (typeof plugin.onLoad === "function") {
          plugin.onLoad(handle);
        }
        sendResponse(id, { ok: true });
        return;

      case "onAction":
        if (!plugin || !handle) {
          throw new Error("Plugin not loaded");
        }
        if (typeof plugin.onAction !== "function") {
          throw new Error("Plugin missing onAction");
        }
        sendResponse(
          id,
          plugin.onAction(handle, { name: msg.action, params: msg.params ?? {} }) ?? { ok: true },
        );
        return;

      case "getMCPActions":
        await ensurePluginLoaded();
        if (typeof plugin.getMCPActions === "function") {
          sendResponse(id, plugin.getMCPActions() ?? []);
        } else {
          sendResponse(id, []);
        }
        return;

      default:
        throw new Error(`Unknown command type: ${msg.type}`);
    }
  } catch (error) {
    sendError(id, error);
  }
}

async function main() {
  writeMessage({ type: "ready" });
  while (true) {
    const msg = readMessageSync();
    if (msg === null) {
      break;
    }
    await handleCommand(msg);
  }
}

main().catch((error) => {
  writeMessage({ type: "fatal", error: error?.message ?? String(error) });
  process.exit(1);
});
"""
