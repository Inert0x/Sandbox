"""
Sandbox backend service (FastAPI + WebSocket).
"""

from __future__ import annotations

import asyncio
import json
from contextlib import asynccontextmanager
from pathlib import Path
import uuid

from fastapi import FastAPI, File, HTTPException, UploadFile, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from .kernel import SandboxKernel
from .loader import PluginLoader
from .mcp_bridge import MCPBridge
from .models import (
    ExecuteRequest,
    ExecuteResponse,
    KernelState,
    LoadPluginRequest,
    MCPActionSchema,
    PluginInfo,
)
from .websocket_manager import WebSocketManager


kernel = SandboxKernel()
loader = PluginLoader(kernel)
bridge = MCPBridge(kernel, loader)
ws_manager = WebSocketManager()
uploaded_plugins_root = Path(__file__).parent.parent / ".uploaded_plugins"
uploaded_plugins_root.mkdir(parents=True, exist_ok=True)


def _serialize_kernel_state() -> dict:
    return {
        "frames": [f.model_dump() for f in kernel.get_frames()],
        "objects": [o.model_dump() for o in kernel.get_objects()],
        "envvars": [{"descriptor": e.descriptor.model_dump(), "value": e.value} for e in kernel.get_envvars()],
        "viewports": [v.model_dump() for v in kernel.get_viewports()],
    }


def _serialize_plugins() -> dict:
    return {
        "plugins": [
            {
                "id": p.id,
                "name": p.name,
                "version": p.version,
                "description": p.description,
                "actions": [
                    {
                        "name": a.name,
                        "description": a.description,
                        "input_schema": {
                            k: (v.model_dump() if hasattr(v, "model_dump") else v)
                            for k, v in (a.input_schema or {}).items()
                        },
                        "example": a.example,
                    }
                    for a in p.get_mcp_actions()
                ],
            }
            for p in loader.get_loaded()
        ]
    }


def on_kernel_event(event) -> None:
    asyncio.create_task(
        ws_manager.broadcast(
            event.name,
            {
                "id": event.id,
                "name": event.name,
                "data": event.data,
                "ts": event.ts,
            },
        )
    )


kernel.on_event(on_kernel_event)


@asynccontextmanager
async def lifespan(_: FastAPI):
    # Do not auto-load plugins at startup. Plugins are loaded explicitly by user actions.
    yield


app = FastAPI(
    title="Sandbox",
    description="AI-controllable simulation sandbox",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/api/plugins", response_model=list[PluginInfo])
async def get_plugins():
    plugins = loader.get_loaded()
    return [
        PluginInfo(
            id=p.id,
            name=p.name,
            version=p.version,
            description=p.description,
            actions=[
                MCPActionSchema(
                    name=a.name,
                    description=a.description,
                    input_schema=a.input_schema,
                    example=a.example,
                )
                for a in p.get_mcp_actions()
            ],
        )
        for p in plugins
    ]


@app.post("/api/plugins/load")
async def load_plugin(request: LoadPluginRequest):
    try:
        plugin_id = loader.load(request.path)
        await ws_manager.broadcast("plugin:loaded", {"plugin_id": plugin_id})
        return {"ok": True, "plugin_id": plugin_id}
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


def _normalize_upload_path(raw_name: str) -> Path:
    normalized = raw_name.replace("\\", "/")
    path = Path(normalized)
    if path.is_absolute():
        raise ValueError(f"Invalid file path in upload: {raw_name}")

    parts = [part for part in path.parts if part not in ("", ".")]
    if not parts:
        raise ValueError(f"Invalid file path in upload: {raw_name}")
    if any(part == ".." for part in parts):
        raise ValueError(f"Invalid file path in upload: {raw_name}")

    return Path(*parts)


@app.post("/api/plugins/upload")
async def upload_plugin(files: list[UploadFile] = File(...)):
    if not files:
        raise HTTPException(status_code=400, detail="No files uploaded")

    staging_root = uploaded_plugins_root / f"upload-{uuid.uuid4().hex}"
    staging_root.mkdir(parents=True, exist_ok=True)

    try:
        for upload in files:
            relative_path = _normalize_upload_path(upload.filename or "")
            target_path = staging_root / relative_path
            target_path.parent.mkdir(parents=True, exist_ok=True)
            content = await upload.read()
            target_path.write_bytes(content)

        manifests = list(staging_root.rglob("plugin.json"))
        if not manifests:
            raise HTTPException(status_code=400, detail='Uploaded folder does not contain "plugin.json"')
        if len(manifests) > 1:
            raise HTTPException(
                status_code=400,
                detail="Uploaded folder contains multiple plugin.json files. Upload one plugin folder at a time.",
            )

        plugin_folder = manifests[0].parent
        plugin_id = loader.load(str(plugin_folder))
        await ws_manager.broadcast("plugin:loaded", {"plugin_id": plugin_id})
        return {"ok": True, "plugin_id": plugin_id}
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))
    finally:
        for upload in files:
            await upload.close()


class UnloadPluginRequest(BaseModel):
    plugin_id: str


@app.post("/api/plugins/unload")
async def unload_plugin(request: UnloadPluginRequest):
    try:
        loader.unload(request.plugin_id)
        await ws_manager.broadcast("plugin:unloaded", {"plugin_id": request.plugin_id})
        return {"ok": True}
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


@app.get("/api/kernel/state", response_model=KernelState)
async def get_kernel_state():
    return KernelState(
        frames=kernel.get_frames(),
        objects=kernel.get_objects(),
        envvars=kernel.get_envvars(),
        viewports=kernel.get_viewports(),
        events=kernel.get_event_log(50),
    )


@app.post("/api/execute", response_model=ExecuteResponse)
async def execute_action(request: ExecuteRequest):
    result = bridge.handle(request.plugin, request.action, request.params)
    if result.get("ok", True):
        return ExecuteResponse(ok=True, result=result)
    return ExecuteResponse(ok=False, error=result.get("error"))


@app.get("/api/mcp/description")
async def get_mcp_description():
    return {"description": bridge.get_description()}


@app.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket):
    await ws_manager.connect(websocket)
    print(f"[WS] Client connected. Total: {ws_manager.connection_count}")

    try:
        await ws_manager.send_to(websocket, "kernel:state", _serialize_kernel_state())
        await ws_manager.send_to(websocket, "plugins:list", _serialize_plugins())

        while True:
            data = await websocket.receive_text()
            try:
                msg = json.loads(data)
                msg_type = msg.get("type")

                if msg_type == "execute":
                    result = bridge.handle(
                        msg.get("plugin", ""),
                        msg.get("action", ""),
                        msg.get("params", {}),
                    )
                    await ws_manager.send_to(websocket, "execute:result", result)
                elif msg_type == "get_state":
                    await ws_manager.send_to(websocket, "kernel:state", _serialize_kernel_state())
                elif msg_type == "get_plugins":
                    await ws_manager.send_to(websocket, "plugins:list", _serialize_plugins())
            except Exception as e:
                await ws_manager.send_to(websocket, "error", {"message": str(e)})
    except WebSocketDisconnect:
        pass
    finally:
        await ws_manager.disconnect(websocket)
        print(f"[WS] Client disconnected. Total: {ws_manager.connection_count}")


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="0.0.0.0", port=8000)
