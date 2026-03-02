"""
Sandbox kernel: single source of truth for frames, objects, env vars and renderers.
"""

from __future__ import annotations

from copy import deepcopy
from typing import Any, Callable, Dict, List, Optional
import time

from .models import (
    EnvVarDescriptor,
    EnvVarEntry,
    Event,
    ReferenceFrame,
    RendererDescriptor,
    SandboxObject,
    ViewportInfo,
)


class PermissionError(Exception):
    pass


class CapabilityHandle:
    """Restricted API exposed to each plugin."""

    def __init__(self, kernel: "SandboxKernel", plugin_id: str):
        self._kernel = kernel
        self.plugin_id = plugin_id

    def request_permission(self, grant: dict) -> None:
        self._kernel._add_permission(self.plugin_id, grant)
        self._kernel._emit("kernel:permission_granted", {"plugin_id": self.plugin_id, "grant": grant})

    def register_frame(self, frame: dict) -> ReferenceFrame:
        frame_id = frame.get("id", "")
        self._kernel._check_perm(self.plugin_id, "frame", frame_id, "write")
        if frame_id in self._kernel._frames:
            raise ValueError(f'Frame "{frame_id}" already exists')

        ref_frame = ReferenceFrame(
            id=frame_id,
            type=frame["type"],
            plugin_owner=self.plugin_id,
            meta=frame.get("meta", {}),
        )
        self._kernel._frames[ref_frame.id] = ref_frame
        self._kernel._emit("kernel:frame_registered", {"plugin_id": self.plugin_id, "frame_id": ref_frame.id})
        return deepcopy(ref_frame)

    def get_frame(self, frame_id: str) -> Optional[ReferenceFrame]:
        self._kernel._check_perm(self.plugin_id, "frame", frame_id, "read")
        frame = self._kernel._frames.get(frame_id)
        return deepcopy(frame) if frame else None

    def create_object(self, obj: dict) -> str:
        obj_type = obj.get("type", "")
        self._kernel._check_perm(self.plugin_id, "object", obj_type, "create")

        frame_id = obj.get("frameId", obj.get("frame_id", "__global__"))
        if frame_id not in self._kernel._frames:
            raise ValueError(f'Frame "{frame_id}" not found')

        obj_id = obj.get("id") or f"{self.plugin_id}::{obj_type}::{int(time.time() * 1000)}"
        if obj_id in self._kernel._objects:
            raise ValueError(f'Object "{obj_id}" already exists')

        sandbox_obj = SandboxObject(
            id=obj_id,
            frame_id=frame_id,
            type=obj_type,
            plugin_owner=self.plugin_id,
            position=obj.get("position"),
            state=obj.get("state", {}),
            tags=obj.get("tags", []),
        )
        self._kernel._objects[obj_id] = sandbox_obj
        self._kernel._emit("sandbox:object_created", {"plugin_id": self.plugin_id, "object_id": obj_id})
        return obj_id

    def get_object(self, object_id: str) -> Optional[SandboxObject]:
        obj = self._kernel._objects.get(object_id)
        if not obj:
            return None
        self._kernel._check_perm(self.plugin_id, "object", obj.type, "read")
        return deepcopy(obj)

    def query_objects(self, query: dict = None) -> List[SandboxObject]:
        query = query or {}
        obj_type = query.get("type")
        frame_id = query.get("frameId", query.get("frame_id"))
        tags = query.get("tags")

        results: List[SandboxObject] = []
        for obj in self._kernel._objects.values():
            if obj_type and obj.type != obj_type:
                continue
            if frame_id and obj.frame_id != frame_id:
                continue
            if tags and not all(tag in obj.tags for tag in tags):
                continue
            if self._kernel._has_perm(self.plugin_id, "object", obj.type, "read"):
                results.append(deepcopy(obj))
        return results

    def update_object(self, object_id: str, patch: dict) -> SandboxObject:
        obj = self._kernel._objects.get(object_id)
        if not obj:
            raise ValueError(f'Object "{object_id}" not found')
        self._kernel._check_perm(self.plugin_id, "object", obj.type, "write")

        if "position" in patch:
            obj.position = patch["position"]
        if "state" in patch:
            obj.state = {**obj.state, **patch["state"]}
        if "tags" in patch:
            obj.tags = patch["tags"]

        self._kernel._emit("sandbox:object_updated", {"plugin_id": self.plugin_id, "object_id": object_id})
        return deepcopy(obj)

    def destroy_object(self, object_id: str) -> None:
        obj = self._kernel._objects.get(object_id)
        if not obj:
            return
        self._kernel._check_perm(self.plugin_id, "object", obj.type, "destroy")
        del self._kernel._objects[object_id]
        self._kernel._emit("sandbox:object_destroyed", {"plugin_id": self.plugin_id, "object_id": object_id})

    def register_envvar(self, descriptor: dict) -> None:
        key = descriptor["key"]
        self._kernel._check_perm(self.plugin_id, "envvar", key, "register")
        if key in self._kernel._envvars:
            raise ValueError(f'EnvVar "{key}" already registered')

        env_desc = EnvVarDescriptor(
            key=key,
            default_value=descriptor.get("defaultValue", descriptor.get("default_value", "")),
            owner=self.plugin_id,
            writable=descriptor.get("writable", ["*"]),
            readable=descriptor.get("readable", ["*"]),
            persist=descriptor.get("persist", False),
            description=descriptor.get("description", ""),
        )
        self._kernel._envvars[key] = EnvVarEntry(descriptor=env_desc, value=env_desc.default_value)
        self._kernel._emit("kernel:envvar_registered", {"plugin_id": self.plugin_id, "key": key})

    def get_envvar(self, key: str) -> str:
        entry = self._kernel._envvars.get(key)
        if not entry:
            raise ValueError(f'EnvVar "{key}" not found')

        readable = entry.descriptor.readable
        if "*" not in readable and self.plugin_id not in readable:
            raise PermissionError(
                f'Plugin "{self.plugin_id}" has no read permission on envvar "{key}"'
            )
        return entry.value

    def set_envvar(self, key: str, value: str) -> None:
        if not isinstance(value, str):
            raise TypeError(f'EnvVar value must be a string. Got: {type(value).__name__}')

        entry = self._kernel._envvars.get(key)
        if not entry:
            raise ValueError(f'EnvVar "{key}" not found')

        writable = entry.descriptor.writable
        if "*" not in writable and self.plugin_id not in writable:
            raise PermissionError(
                f'Plugin "{self.plugin_id}" has no write permission on envvar "{key}"'
            )

        old_value = entry.value
        entry.value = value
        self._kernel._emit(
            "sandbox:envvar_changed",
            {
                "plugin_id": self.plugin_id,
                "key": key,
                "old_value": old_value,
                "new_value": value,
            },
        )

    def register_renderer(self, descriptor: dict) -> str:
        self._kernel._check_perm(self.plugin_id, "renderer", "renderer", "register")

        viewport_id = descriptor.get("viewportId", descriptor.get("viewport_id"))
        token = f"rt::{self.plugin_id}::{viewport_id}::{int(time.time() * 1000)}"

        renderer_desc = RendererDescriptor(
            viewport_id=viewport_id,
            min_size=descriptor.get("minSize", descriptor.get("min_size")),
            aspect_ratio=descriptor.get("aspectRatio", descriptor.get("aspect_ratio")),
        )
        self._kernel._viewports[token] = ViewportInfo(
            viewport_id=viewport_id,
            plugin_id=self.plugin_id,
            descriptor=renderer_desc,
            html="",
        )
        self._kernel._emit(
            "kernel:renderer_registered",
            {"plugin_id": self.plugin_id, "viewport_id": viewport_id, "token": token},
        )
        return token

    def update(self, render_token: str, html: str) -> None:
        self._kernel._check_perm(self.plugin_id, "renderer", "renderer", "update")

        viewport = self._kernel._viewports.get(render_token)
        if not viewport:
            raise ValueError(f'renderToken "{render_token}" is invalid or revoked')
        if viewport.plugin_id != self.plugin_id:
            raise PermissionError(f'renderToken does not belong to "{self.plugin_id}"')

        viewport.html = html
        self._kernel._emit(
            "renderer:update",
            {
                "plugin_id": self.plugin_id,
                "viewport_id": viewport.viewport_id,
                "render_token": render_token,
                "html": html,
            },
        )

    def emit(self, event_name: str, data: Any) -> None:
        self._kernel._check_perm(self.plugin_id, "event", event_name, "emit")
        self._kernel._emit(f"{self.plugin_id}:{event_name}", data)

    def on(self, pattern: str, callback: Callable) -> None:
        self._kernel._check_perm(self.plugin_id, "event", pattern, "listen")
        if pattern not in self._kernel._listeners:
            self._kernel._listeners[pattern] = []
        self._kernel._listeners[pattern].append(callback)


class SandboxKernel:
    def __init__(self):
        self._frames: Dict[str, ReferenceFrame] = {}
        self._objects: Dict[str, SandboxObject] = {}
        self._envvars: Dict[str, EnvVarEntry] = {}
        self._permissions: Dict[str, List[dict]] = {}
        self._viewports: Dict[str, ViewportInfo] = {}
        self._event_bus: List[Event] = []
        self._listeners: Dict[str, List[Callable]] = {}
        self._on_event_callbacks: List[Callable] = []

        self._frames["__global__"] = ReferenceFrame(
            id="__global__",
            type="abstract",
            plugin_owner="kernel",
            meta={},
        )

    def make_handle(self, plugin_id: str) -> CapabilityHandle:
        self._permissions[plugin_id] = []
        return CapabilityHandle(self, plugin_id)

    def unload_plugin(self, plugin_id: str) -> None:
        for object_id, obj in list(self._objects.items()):
            if obj.plugin_owner == plugin_id:
                del self._objects[object_id]

        for frame_id, frame in list(self._frames.items()):
            if frame.plugin_owner == plugin_id:
                del self._frames[frame_id]

        for key, envvar in list(self._envvars.items()):
            if envvar.descriptor.owner == plugin_id and not envvar.descriptor.persist:
                del self._envvars[key]

        for token, viewport in list(self._viewports.items()):
            if viewport.plugin_id == plugin_id:
                del self._viewports[token]

        self._permissions.pop(plugin_id, None)
        self._emit("kernel:plugin_unloaded", {"plugin_id": plugin_id})

    def on_event(self, callback: Callable) -> None:
        self._on_event_callbacks.append(callback)

    def _add_permission(self, plugin_id: str, grant: dict) -> None:
        if plugin_id not in self._permissions:
            self._permissions[plugin_id] = []
        self._permissions[plugin_id].append(grant)

    def _check_perm(self, plugin_id: str, resource: str, target: str, op: str) -> None:
        if not self._has_perm(plugin_id, resource, target, op):
            raise PermissionError(
                f'Permission denied: plugin "{plugin_id}" cannot {op} on {resource}:"{target}"'
            )

    def _has_perm(self, plugin_id: str, resource: str, target: str, op: str) -> bool:
        grants = self._permissions.get(plugin_id, [])
        for grant in grants:
            if grant.get("resource") != resource:
                continue
            if op not in grant.get("ops", []):
                continue

            if resource == "renderer":
                return True

            pattern = grant.get("frameId") or grant.get("frame_id") or grant.get("pattern") or ""
            if pattern == "*":
                return True
            if pattern.endswith(".*"):
                if target.startswith(pattern[:-1]):
                    return True
            if pattern == target:
                return True

        return False

    def _emit(self, name: str, data: Any) -> None:
        event = Event(name=name, data=data)
        self._event_bus.insert(0, event)
        if len(self._event_bus) > 500:
            self._event_bus.pop()

        for pattern, callbacks in self._listeners.items():
            if self._event_matches(pattern, name):
                for callback in callbacks:
                    try:
                        callback(event)
                    except Exception:
                        pass

        for callback in self._on_event_callbacks:
            try:
                callback(event)
            except Exception:
                pass

    @staticmethod
    def _event_matches(pattern: str, event_name: str) -> bool:
        if pattern == "*":
            return True
        if pattern.endswith("*"):
            return event_name.startswith(pattern[:-1])
        return event_name == pattern

    def get_envvars(self) -> List[EnvVarEntry]:
        return list(self._envvars.values())

    def get_frames(self) -> List[ReferenceFrame]:
        return list(self._frames.values())

    def get_objects(self) -> List[SandboxObject]:
        return list(self._objects.values())

    def get_event_log(self, n: int = 100) -> List[Event]:
        return self._event_bus[:n]

    def get_viewports(self) -> List[ViewportInfo]:
        return list(self._viewports.values())
