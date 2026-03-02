"""
Pydantic models used by the sandbox backend.
"""

from __future__ import annotations

from datetime import datetime
import uuid
from typing import Any, Dict, List, Literal, Optional, Union

from pydantic import BaseModel, ConfigDict, Field


class ReferenceFrame(BaseModel):
    id: str
    type: str
    plugin_owner: str
    meta: Dict[str, Any] = Field(default_factory=dict)


class SandboxObject(BaseModel):
    id: str
    frame_id: str
    type: str
    plugin_owner: str
    position: Any = None
    state: Dict[str, Any] = Field(default_factory=dict)
    tags: List[str] = Field(default_factory=list)


class EnvVarDescriptor(BaseModel):
    key: str
    default_value: str
    owner: str
    writable: List[str] = Field(default_factory=lambda: ["*"])
    readable: List[str] = Field(default_factory=lambda: ["*"])
    persist: bool = False
    description: str = ""


class EnvVarEntry(BaseModel):
    descriptor: EnvVarDescriptor
    value: str


class FramePermission(BaseModel):
    resource: Literal["frame"] = "frame"
    frame_id: str
    ops: List[Literal["read", "write"]]


class ObjectPermission(BaseModel):
    resource: Literal["object"] = "object"
    pattern: str
    ops: List[Literal["read", "write", "create", "destroy"]]


class EnvVarPermission(BaseModel):
    resource: Literal["envvar"] = "envvar"
    pattern: str
    ops: List[Literal["read", "write", "register"]]


class EventPermission(BaseModel):
    resource: Literal["event"] = "event"
    pattern: str
    ops: List[Literal["emit", "listen"]]


class RendererPermission(BaseModel):
    resource: Literal["renderer"] = "renderer"
    ops: List[Literal["register", "update"]]


PermissionGrant = Union[
    FramePermission,
    ObjectPermission,
    EnvVarPermission,
    EventPermission,
    RendererPermission,
]


class RendererDescriptor(BaseModel):
    viewport_id: str
    min_size: Optional[Dict[str, int]] = None
    aspect_ratio: Optional[float] = None


class ViewportInfo(BaseModel):
    viewport_id: str
    plugin_id: str
    descriptor: RendererDescriptor
    html: str = ""


class Event(BaseModel):
    id: str = Field(default_factory=lambda: f"{datetime.now().timestamp()}-{uuid.uuid4().hex[:6]}")
    name: str
    data: Any
    ts: str = Field(default_factory=lambda: datetime.now().isoformat())


class MCPActionParamSchema(BaseModel):
    type: str
    description: str = ""
    required: bool = False


class MCPActionSchema(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    name: str
    description: str
    input_schema: Dict[str, MCPActionParamSchema] = Field(default_factory=dict, alias="inputSchema")
    example: Optional[Dict[str, Any]] = None


class PluginManifest(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    id: str
    name: str
    version: str
    entry: str
    description: str = ""
    author: str = ""
    sandbox_version: str = Field(default=">=1.0.0", alias="sandboxVersion")


class ExecuteRequest(BaseModel):
    plugin: str
    action: str
    params: Dict[str, Any] = Field(default_factory=dict)


class ExecuteResponse(BaseModel):
    ok: bool
    error: Optional[str] = None
    result: Optional[Any] = None


class LoadPluginRequest(BaseModel):
    path: str


class PluginInfo(BaseModel):
    id: str
    name: str
    version: str
    description: str
    actions: List[MCPActionSchema]


class KernelState(BaseModel):
    frames: List[ReferenceFrame]
    objects: List[SandboxObject]
    envvars: List[EnvVarEntry]
    viewports: List[ViewportInfo]
    events: List[Event]
