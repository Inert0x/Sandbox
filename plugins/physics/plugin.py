"""
Physics plugin v1.0.0.
"""

from __future__ import annotations

import json
import math
import time
from typing import Any, Dict, Optional


FRAME_ID = "physics.world"
BODY_TYPE = "physics.body"
WORLD_W = 800
WORLD_H = 600
BASE_DT = 1.0 / 60.0
MAX_SYNC_SECONDS = 3.0
MIN_MASS = 0.001

ENV_DEFAULTS = {
    "physics.gravity_x": "0",
    "physics.gravity_y": "9.8",
    "physics.time_scale": "1.0",
    "physics.is_paused": "false",
    "physics.body_count": "0",
}
MUTABLE_ENV_KEYS = {"gravity_x", "gravity_y", "time_scale", "is_paused"}


class Plugin:
    id = "physics"
    name = "Physics"
    version = "1.0.0"

    def __init__(self):
        self._handle = None
        self._token = None
        self._last_sync_at = time.monotonic()

    def on_load(self, handle):
        self._handle = handle
        self._last_sync_at = time.monotonic()

        handle.request_permission({"resource": "frame", "frameId": FRAME_ID, "ops": ["read", "write"]})
        handle.request_permission(
            {"resource": "object", "pattern": "physics.*", "ops": ["read", "write", "create", "destroy"]}
        )
        handle.request_permission(
            {"resource": "envvar", "pattern": "physics.*", "ops": ["read", "write", "register"]}
        )
        handle.request_permission({"resource": "event", "pattern": "command", "ops": ["emit"]})
        handle.request_permission({"resource": "renderer", "ops": ["register", "update"]})

        handle.register_frame(
            {
                "id": FRAME_ID,
                "type": "continuous2d",
                "meta": {
                    "width": WORLD_W,
                    "height": WORLD_H,
                    "gravity": {"x": 0.0, "y": 9.8},
                    "origin": "top-left",
                    "unit": "px",
                },
            }
        )

        self._register_envvars()
        self._token = handle.register_renderer(
            {
                "viewportId": "physics.main",
                "minSize": {"w": WORLD_W, "h": WORLD_H},
                "aspectRatio": WORLD_W / WORLD_H,
            }
        )
        self._render()

    def on_action(self, _handle, action):
        name = action.get("name")
        params = action.get("params", {})

        if name == "spawn_body":
            return self._spawn_body(params)
        if name == "apply_force":
            return self._apply_force(params)
        if name == "apply_impulse":
            return self._apply_impulse(params)
        if name == "observe":
            return self._observe(params)
        if name == "set_env":
            return self._set_env(params)
        if name == "destroy_body":
            return self._destroy_body(params)
        if name == "reset":
            return self._reset()

        return {"ok": False, "error": f"Unknown action: {name}"}

    def get_mcp_actions(self):
        return [
            {
                "name": "spawn_body",
                "description": (
                    "Spawn a rigid body in the 2D world. "
                    "Use label as a stable identifier for later actions. "
                    "Coordinate system: top-left origin, +X right, +Y down, world size 800x600."
                ),
                "input_schema": {
                    "label": {"type": "string", "description": "Unique body label.", "required": True},
                    "shape": {"type": "string", "description": "circle or rect.", "required": True},
                    "x": {"type": "number", "description": "X coordinate (0-800).", "required": True},
                    "y": {"type": "number", "description": "Y coordinate (0-600).", "required": True},
                    "radius": {
                        "type": "number",
                        "description": "Circle radius (required when shape=circle).",
                        "required": False,
                    },
                    "width": {
                        "type": "number",
                        "description": "Rectangle width (required when shape=rect).",
                        "required": False,
                    },
                    "height": {
                        "type": "number",
                        "description": "Rectangle height (required when shape=rect).",
                        "required": False,
                    },
                    "isStatic": {
                        "type": "boolean",
                        "description": "Static body toggle. Default false.",
                        "required": False,
                    },
                    "mass": {"type": "number", "description": "Body mass. Default 1.0.", "required": False},
                    "restitution": {
                        "type": "number",
                        "description": "Bounciness in [0,1]. Default 0.8.",
                        "required": False,
                    },
                    "friction": {
                        "type": "number",
                        "description": "Friction in [0,1]. Default 0.1.",
                        "required": False,
                    },
                },
                "example": {"label": "ball_1", "shape": "circle", "x": 400, "y": 50, "radius": 20},
            },
            {
                "name": "apply_force",
                "description": (
                    "Apply continuous force to a body. "
                    "The force remains active until apply_force is called again for the same label."
                ),
                "input_schema": {
                    "label": {"type": "string", "description": "Target body label.", "required": True},
                    "fx": {"type": "number", "description": "Force on X axis.", "required": True},
                    "fy": {"type": "number", "description": "Force on Y axis.", "required": True},
                },
                "example": {"label": "ball_1", "fx": 0.05, "fy": -0.1},
            },
            {
                "name": "apply_impulse",
                "description": "Apply one-shot impulse to a body.",
                "input_schema": {
                    "label": {"type": "string", "description": "Target body label.", "required": True},
                    "ix": {"type": "number", "description": "Impulse on X axis.", "required": True},
                    "iy": {"type": "number", "description": "Impulse on Y axis.", "required": True},
                },
                "example": {"label": "ball_1", "ix": 0.02, "iy": -0.05},
            },
            {
                "name": "observe",
                "description": "Return world snapshot (position, velocity, kinetic energy) for all or selected bodies.",
                "input_schema": {
                    "labels": {
                        "type": "array",
                        "description": "Optional label list; if omitted returns all bodies.",
                        "required": False,
                    }
                },
                "example": {},
            },
            {
                "name": "set_env",
                "description": "Set environment variable: gravity_x, gravity_y, time_scale, or is_paused.",
                "input_schema": {
                    "key": {"type": "string", "description": "Key without physics. prefix.", "required": True},
                    "value": {"type": "string", "description": "String value.", "required": True},
                },
                "example": {"key": "time_scale", "value": "0.5"},
            },
            {
                "name": "destroy_body",
                "description": "Destroy one body by label.",
                "input_schema": {
                    "label": {"type": "string", "description": "Target body label.", "required": True}
                },
                "example": {"label": "ball_1"},
            },
            {
                "name": "reset",
                "description": "Reset world: remove bodies and restore all env vars to defaults.",
                "input_schema": {},
                "example": {},
            },
        ]

    def _register_envvars(self):
        descriptors = [
            {
                "key": "physics.gravity_x",
                "defaultValue": ENV_DEFAULTS["physics.gravity_x"],
                "description": "Gravity X component, default 0.",
            },
            {
                "key": "physics.gravity_y",
                "defaultValue": ENV_DEFAULTS["physics.gravity_y"],
                "description": "Gravity Y component, default 9.8 (down).",
            },
            {
                "key": "physics.time_scale",
                "defaultValue": ENV_DEFAULTS["physics.time_scale"],
                "description": "Time scale, default 1.0.",
            },
            {
                "key": "physics.is_paused",
                "defaultValue": ENV_DEFAULTS["physics.is_paused"],
                "description": "Paused flag: true or false.",
            },
            {
                "key": "physics.body_count",
                "defaultValue": ENV_DEFAULTS["physics.body_count"],
                "description": "Body count maintained by plugin.",
            },
        ]

        for descriptor in descriptors:
            self._handle.register_envvar(
                {
                    **descriptor,
                    "owner": "physics",
                    "readable": ["*"],
                    "writable": ["physics"],
                    "persist": False,
                }
            )

    def _spawn_body(self, params: Dict[str, Any]):
        self._sync_to_now()

        label = params.get("label")
        shape = params.get("shape")
        if not isinstance(label, str) or not label.strip():
            return {"ok": False, "error": "label is required"}
        label = label.strip()
        if shape not in ("circle", "rect"):
            return {"ok": False, "error": "shape must be circle or rect"}
        if self._get_body(label):
            return {"ok": False, "error": f'Body "{label}" already exists'}

        x = self._to_float(params.get("x"), None)
        y = self._to_float(params.get("y"), None)
        if x is None or y is None:
            return {"ok": False, "error": "x and y must be numbers"}

        radius = self._to_float(params.get("radius"), None)
        width = self._to_float(params.get("width"), None)
        height = self._to_float(params.get("height"), None)
        if shape == "circle" and (radius is None or radius <= 0):
            return {"ok": False, "error": "circle requires positive radius"}
        if shape == "rect" and (width is None or height is None or width <= 0 or height <= 0):
            return {"ok": False, "error": "rect requires positive width and height"}

        is_static = bool(params.get("isStatic", False))
        mass = self._to_float(params.get("mass"), 1.0)
        restitution = self._clamp(self._to_float(params.get("restitution"), 0.8), 0.0, 1.0)
        friction = self._clamp(self._to_float(params.get("friction"), 0.1), 0.0, 1.0)
        if mass <= 0:
            return {"ok": False, "error": "mass must be > 0"}

        self._handle.create_object(
            {
                "id": self._body_id(label),
                "frameId": FRAME_ID,
                "type": BODY_TYPE,
                "position": [x, y],
                "state": {
                    "label": label,
                    "shape": shape,
                    "radius": radius if shape == "circle" else None,
                    "width": width if shape == "rect" else None,
                    "height": height if shape == "rect" else None,
                    "isStatic": is_static,
                    "mass": mass,
                    "restitution": restitution,
                    "friction": friction,
                    "vx": 0.0,
                    "vy": 0.0,
                    "angularVelocity": 0.0,
                    "isSleeping": False,
                    "pendingForce": None,
                    "pendingImpulse": None,
                },
                "tags": [shape, "static" if is_static else "dynamic"],
            }
        )

        self._update_body_count()
        self._step_world(BASE_DT)
        self._render()
        return {"ok": True, "spawned": label}

    def _apply_force(self, params: Dict[str, Any]):
        self._sync_to_now()

        label = params.get("label")
        if not isinstance(label, str) or not label.strip():
            return {"ok": False, "error": "label is required"}
        body = self._get_body(label.strip())
        if not body:
            return {"ok": False, "error": f'Body "{label}" not found'}
        if body.state.get("isStatic"):
            return {"ok": False, "error": "Cannot apply force to static body"}

        fx = self._to_float(params.get("fx"), None)
        fy = self._to_float(params.get("fy"), None)
        if fx is None or fy is None:
            return {"ok": False, "error": "fx and fy must be numbers"}

        next_state = dict(body.state)
        next_state["pendingForce"] = {"x": fx, "y": fy}
        self._handle.update_object(body.id, {"state": next_state})

        self._send_command({"type": "apply_force", "label": next_state["label"], "fx": fx, "fy": fy})
        self._step_world(BASE_DT)
        return {"ok": True, "applied": next_state["label"], "force": {"x": fx, "y": fy}}

    def _apply_impulse(self, params: Dict[str, Any]):
        self._sync_to_now()

        label = params.get("label")
        if not isinstance(label, str) or not label.strip():
            return {"ok": False, "error": "label is required"}
        body = self._get_body(label.strip())
        if not body:
            return {"ok": False, "error": f'Body "{label}" not found'}
        if body.state.get("isStatic"):
            return {"ok": False, "error": "Cannot apply impulse to static body"}

        ix = self._to_float(params.get("ix"), None)
        iy = self._to_float(params.get("iy"), None)
        if ix is None or iy is None:
            return {"ok": False, "error": "ix and iy must be numbers"}

        next_state = dict(body.state)
        next_state["pendingImpulse"] = {"x": ix, "y": iy}
        self._handle.update_object(body.id, {"state": next_state})

        self._send_command({"type": "apply_impulse", "label": next_state["label"], "ix": ix, "iy": iy})
        self._step_world(BASE_DT)
        return {"ok": True, "applied": next_state["label"], "impulse": {"x": ix, "y": iy}}

    def _observe(self, params: Dict[str, Any]):
        self._sync_to_now()

        labels = params.get("labels")
        label_set: Optional[set[str]] = None
        if labels is not None:
            if not isinstance(labels, list) or not all(isinstance(item, str) for item in labels):
                return {"ok": False, "error": "labels must be an array of strings"}
            label_set = {item.strip() for item in labels}

        bodies = self._handle.query_objects({"type": BODY_TYPE})
        filtered = [
            body for body in bodies if label_set is None or body.state.get("label", "") in label_set
        ]

        snapshot = []
        for body in filtered:
            state = body.state
            vx = self._to_float(state.get("vx"), 0.0)
            vy = self._to_float(state.get("vy"), 0.0)
            mass = max(MIN_MASS, self._to_float(state.get("mass"), 1.0))
            snapshot.append(
                {
                    "label": state.get("label", body.id),
                    "shape": state.get("shape", "circle"),
                    "position": {"x": float(body.position[0]), "y": float(body.position[1])},
                    "velocity": {"x": vx, "y": vy},
                    "angularVelocity": self._to_float(state.get("angularVelocity"), 0.0),
                    "isStatic": bool(state.get("isStatic", False)),
                    "isSleeping": bool(state.get("isSleeping", False)),
                    "kineticEnergy": 0.5 * mass * (vx * vx + vy * vy),
                }
            )

        summary = "; ".join(
            [
                f"{item['label']}: pos({item['position']['x']:.1f}, {item['position']['y']:.1f}) "
                f"vel({item['velocity']['x']:.2f}, {item['velocity']['y']:.2f})"
                for item in snapshot
            ]
        )

        return {"ok": True, "bodies": snapshot, "summary": summary, "bodyCount": len(snapshot)}

    def _set_env(self, params: Dict[str, Any]):
        self._sync_to_now()

        key = params.get("key")
        value = params.get("value")
        if not isinstance(key, str) or key not in MUTABLE_ENV_KEYS:
            readable = ", ".join(sorted(MUTABLE_ENV_KEYS))
            return {"ok": False, "error": f"Unsupported key: {key}. Allowed: {readable}"}
        if not isinstance(value, str):
            return {"ok": False, "error": "value must be string"}

        if key == "is_paused":
            if value not in ("true", "false"):
                return {"ok": False, "error": "is_paused must be \"true\" or \"false\""}
        else:
            try:
                float(value)
            except Exception:
                return {"ok": False, "error": f"{key} must be a numeric string"}

        full_key = f"physics.{key}"
        self._handle.set_envvar(full_key, value)
        if key in ("gravity_x", "gravity_y"):
            self._send_command(
                {
                    "type": "set_gravity",
                    "x": self._get_float_env("physics.gravity_x", 0.0),
                    "y": self._get_float_env("physics.gravity_y", 9.8),
                }
            )
        elif key == "time_scale":
            self._send_command(
                {
                    "type": "set_timescale",
                    "value": self._get_float_env("physics.time_scale", 1.0),
                }
            )
        elif key == "is_paused":
            paused = value == "true"
            self._send_command({"type": "set_paused", "value": paused})
            if not paused:
                self._last_sync_at = time.monotonic()

        return {"ok": True, "key": full_key, "newValue": value}

    def _destroy_body(self, params: Dict[str, Any]):
        self._sync_to_now()

        label = params.get("label")
        if not isinstance(label, str) or not label.strip():
            return {"ok": False, "error": "label is required"}

        body = self._get_body(label.strip())
        if not body:
            return {"ok": False, "error": f'Body "{label}" not found'}

        self._handle.destroy_object(body.id)
        self._update_body_count()
        self._render()
        return {"ok": True, "destroyed": label.strip()}

    def _reset(self):
        for body in self._handle.query_objects({"type": BODY_TYPE}):
            self._handle.destroy_object(body.id)

        for key, value in ENV_DEFAULTS.items():
            self._handle.set_envvar(key, value)

        self._last_sync_at = time.monotonic()
        self._render()
        return {"ok": True, "reset": True}

    def _sync_to_now(self):
        if self._is_paused():
            self._last_sync_at = time.monotonic()
            return

        now = time.monotonic()
        elapsed = max(0.0, now - self._last_sync_at)
        self._last_sync_at = now
        if elapsed <= 0.0:
            return

        elapsed = min(elapsed, MAX_SYNC_SECONDS)
        steps = max(1, int(elapsed / BASE_DT))
        dt = elapsed / steps
        for _ in range(steps):
            self._step_world(dt)

    def _step_world(self, dt: float):
        if self._is_paused():
            return

        gravity_x = self._get_float_env("physics.gravity_x", 0.0)
        gravity_y = self._get_float_env("physics.gravity_y", 9.8)
        time_scale = max(0.0, self._get_float_env("physics.time_scale", 1.0))
        scaled_dt = dt * time_scale
        if scaled_dt <= 0.0:
            return

        bodies = self._handle.query_objects({"type": BODY_TYPE})
        for body in bodies:
            state = dict(body.state)
            x = self._to_float(body.position[0], 0.0)
            y = self._to_float(body.position[1], 0.0)
            is_static = bool(state.get("isStatic", False))

            if is_static:
                self._handle.update_object(
                    body.id,
                    {
                        "state": {
                            "vx": 0.0,
                            "vy": 0.0,
                            "angularVelocity": 0.0,
                            "isSleeping": True,
                            "pendingImpulse": None,
                        }
                    },
                )
                continue

            mass = max(MIN_MASS, self._to_float(state.get("mass"), 1.0))
            restitution = self._clamp(self._to_float(state.get("restitution"), 0.8), 0.0, 1.0)
            friction = self._clamp(self._to_float(state.get("friction"), 0.1), 0.0, 1.0)
            vx = self._to_float(state.get("vx"), 0.0)
            vy = self._to_float(state.get("vy"), 0.0)
            force = state.get("pendingForce") or {"x": 0.0, "y": 0.0}
            impulse = state.get("pendingImpulse") or {"x": 0.0, "y": 0.0}

            impulse_x = self._to_float(impulse.get("x"), 0.0)
            impulse_y = self._to_float(impulse.get("y"), 0.0)
            if impulse_x != 0.0 or impulse_y != 0.0:
                vx += impulse_x / mass
                vy += impulse_y / mass

            force_x = self._to_float(force.get("x"), 0.0)
            force_y = self._to_float(force.get("y"), 0.0)
            ax = gravity_x + (force_x / mass)
            ay = gravity_y + (force_y / mass)

            vx += ax * scaled_dt
            vy += ay * scaled_dt
            x += vx * scaled_dt
            y += vy * scaled_dt

            x, y, vx, vy = self._resolve_bounds(x, y, vx, vy, state, restitution)

            damping = self._clamp(1.0 - friction * 0.08, 0.0, 1.0)
            vx *= damping
            vy *= damping

            if math.isclose(vx, 0.0, abs_tol=1e-6):
                vx = 0.0
            if math.isclose(vy, 0.0, abs_tol=1e-6):
                vy = 0.0

            is_sleeping = abs(vx) < 0.01 and abs(vy) < 0.01 and abs(ax) < 0.01 and abs(ay) < 0.01

            self._handle.update_object(
                body.id,
                {
                    "position": [x, y],
                    "state": {
                        "vx": vx,
                        "vy": vy,
                        "angularVelocity": 0.0,
                        "isSleeping": is_sleeping,
                        "pendingImpulse": None,
                    },
                },
            )

    def _resolve_bounds(self, x: float, y: float, vx: float, vy: float, state: Dict[str, Any], restitution: float):
        shape = state.get("shape", "circle")
        if shape == "rect":
            half_w = max(1.0, self._to_float(state.get("width"), 40.0) / 2.0)
            half_h = max(1.0, self._to_float(state.get("height"), 40.0) / 2.0)
        else:
            radius = max(1.0, self._to_float(state.get("radius"), 20.0))
            half_w = radius
            half_h = radius

        if x - half_w < 0:
            x = half_w
            vx = abs(vx) * restitution
        elif x + half_w > WORLD_W:
            x = WORLD_W - half_w
            vx = -abs(vx) * restitution

        if y - half_h < 0:
            y = half_h
            vy = abs(vy) * restitution
        elif y + half_h > WORLD_H:
            y = WORLD_H - half_h
            vy = -abs(vy) * restitution

        return x, y, vx, vy

    def _render(self):
        bodies = self._handle.query_objects({"type": BODY_TYPE})
        grav_x = self._get_float_env("physics.gravity_x", 0.0)
        grav_y = self._get_float_env("physics.gravity_y", 9.8)
        time_scale = max(0.0, self._get_float_env("physics.time_scale", 1.0))
        is_paused = self._is_paused()

        render_bodies = []
        for body in bodies:
            state = body.state
            render_bodies.append(
                {
                    "label": state.get("label", body.id),
                    "shape": state.get("shape", "circle"),
                    "x": self._to_float(body.position[0], 0.0),
                    "y": self._to_float(body.position[1], 0.0),
                    "radius": max(1.0, self._to_float(state.get("radius"), 20.0)),
                    "width": max(2.0, self._to_float(state.get("width"), 40.0)),
                    "height": max(2.0, self._to_float(state.get("height"), 40.0)),
                    "isStatic": bool(state.get("isStatic", False)),
                    "mass": max(MIN_MASS, self._to_float(state.get("mass"), 1.0)),
                    "restitution": self._clamp(self._to_float(state.get("restitution"), 0.8), 0.0, 1.0),
                    "friction": self._clamp(self._to_float(state.get("friction"), 0.1), 0.0, 1.0),
                    "vx": self._to_float(state.get("vx"), 0.0),
                    "vy": self._to_float(state.get("vy"), 0.0),
                    "pendingForce": state.get("pendingForce"),
                    "pendingImpulse": state.get("pendingImpulse"),
                }
            )

        template = """
<!DOCTYPE html>
<html>
<head>
  <meta charset="utf-8" />
  <script src="https://cdnjs.cloudflare.com/ajax/libs/matter-js/0.19.0/matter.min.js"></script>
</head>
<body style="margin:0;background:#050a16;display:flex;align-items:center;justify-content:center;">
  <div style="font-family: ui-monospace, Menlo, Consolas, monospace; width:100%; padding:10px; color:#e2e8f0; box-sizing:border-box;">
    <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:10px;font-size:12px;">
      <div>Physics v__VERSION__</div>
      <div>bodies=__BODY_COUNT__</div>
    </div>
    <canvas id="physics-canvas" width="__WORLD_W__" height="__WORLD_H__" style="width:100%;max-width:__WORLD_W__px;border:1px solid #334155;border-radius:8px;background:#050a16;"></canvas>
  </div>
  <script>
    (function () {
      const canvas = document.getElementById("physics-canvas");
      const worldWidth = __WORLD_W__;
      const worldHeight = __WORLD_H__;
      let pausedState = __PAUSED__;
      const gravityState = __GRAVITY_JSON__;
      let timeScaleState = __TIME_SCALE__;
      const sourceBodies = __BODIES_JSON__;

      if (!window.Matter) {
        const ctx = canvas.getContext("2d");
        ctx.fillStyle = "#0f172a";
        ctx.fillRect(0, 0, worldWidth, worldHeight);
        ctx.fillStyle = "#e2e8f0";
        ctx.font = "14px ui-monospace, monospace";
        ctx.fillText("Matter.js failed to load", 20, 32);
        return;
      }

      const Engine = Matter.Engine;
      const Render = Matter.Render;
      const Runner = Matter.Runner;
      const Bodies = Matter.Bodies;
      const Body = Matter.Body;
      const World = Matter.World;
      const Events = Matter.Events;
      const Composite = Matter.Composite;

      const engine = Engine.create({ gravity: gravityState });
      engine.timing.timeScale = timeScaleState;

      const render = Render.create({
        canvas: canvas,
        engine: engine,
        options: {
          width: worldWidth,
          height: worldHeight,
          wireframes: false,
          background: "#050a16",
          pixelRatio: 1,
        },
      });

      // Built-in static walls (not exposed to Kernel object store / AI actions).
      const thickness = 50;
      const walls = [
        Bodies.rectangle(400, 625, 800, thickness, { isStatic: true, label: "__wall_bottom__" }),
        Bodies.rectangle(400, -25, 800, thickness, { isStatic: true, label: "__wall_top__" }),
        Bodies.rectangle(-25, 300, thickness, 600, { isStatic: true, label: "__wall_left__" }),
        Bodies.rectangle(825, 300, thickness, 600, { isStatic: true, label: "__wall_right__" }),
      ];
      World.add(engine.world, walls);

      const bodyMap = {};
      const forceMap = {};

      for (const cfg of sourceBodies) {
        const opts = {
          label: cfg.label,
          isStatic: cfg.isStatic,
          restitution: cfg.restitution,
          friction: cfg.friction,
          render: {
            fillStyle: cfg.isStatic ? "#94a3b8" : "#38bdf8",
            strokeStyle: "#0f172a",
            lineWidth: 1.5,
          },
        };

        let body;
        if (cfg.shape === "rect") {
          body = Bodies.rectangle(cfg.x, cfg.y, cfg.width, cfg.height, opts);
        } else {
          body = Bodies.circle(cfg.x, cfg.y, cfg.radius, opts);
        }

        Body.setMass(body, Math.max(cfg.mass || 1, 0.001));
        Body.setVelocity(body, { x: cfg.vx || 0, y: cfg.vy || 0 });
        bodyMap[cfg.label] = body;

        if (cfg.pendingForce) {
          forceMap[cfg.label] = {
            x: Number(cfg.pendingForce.x || 0),
            y: Number(cfg.pendingForce.y || 0),
          };
        }
        if (cfg.pendingImpulse) {
          Body.applyForce(body, body.position, cfg.pendingImpulse);
        }

        World.add(engine.world, body);
      }

      const runner = Runner.create();
      let runnerActive = false;
      Render.run(render);
      if (!pausedState) {
        Runner.run(runner, engine);
        runnerActive = true;
      }

      Events.on(engine, "beforeUpdate", function () {
        for (const label in forceMap) {
          const body = bodyMap[label];
          const force = forceMap[label];
          if (!body || !force || body.isStatic) {
            continue;
          }
          Body.applyForce(body, body.position, force);
        }
      });

      window.addEventListener("message", function (e) {
        const cmd = e.data;
        if (!cmd || !cmd.type) {
          return;
        }

        if (cmd.type === "apply_impulse") {
          const body = bodyMap[cmd.label];
          if (body && !body.isStatic) {
            Body.applyForce(body, body.position, {
              x: Number(cmd.ix || 0),
              y: Number(cmd.iy || 0),
            });
          }
          return;
        }

        if (cmd.type === "apply_force") {
          const body = bodyMap[cmd.label];
          if (body && !body.isStatic) {
            forceMap[cmd.label] = {
              x: Number(cmd.fx || 0),
              y: Number(cmd.fy || 0),
            };
          }
          return;
        }

        if (cmd.type === "set_gravity") {
          gravityState.x = Number(cmd.x || 0);
          gravityState.y = Number(cmd.y || 0);
          engine.gravity.x = gravityState.x;
          engine.gravity.y = gravityState.y;
          return;
        }

        if (cmd.type === "set_timescale") {
          timeScaleState = Math.max(0, Number(cmd.value || 0));
          engine.timing.timeScale = timeScaleState;
          return;
        }

        if (cmd.type === "set_paused") {
          pausedState = !!cmd.value;
          if (pausedState) {
            if (runnerActive) {
              Runner.stop(runner);
              runnerActive = false;
            }
          } else if (!runnerActive) {
            Runner.run(runner, engine);
            runnerActive = true;
          }
        }
      });

      Events.on(render, "afterRender", function () {
        const ctx = render.context;

        ctx.save();
        ctx.fillStyle = "#93c5fd";
        ctx.font = "12px ui-monospace, monospace";
        ctx.fillText("gravity=(" + gravityState.x.toFixed(2) + ", " + gravityState.y.toFixed(2) + ")", 10, 18);
        ctx.fillText("timeScale=" + timeScaleState.toFixed(2), 10, 34);
        ctx.fillText(pausedState ? "status=paused" : "status=running", 10, 50);
        ctx.restore();

        const allBodies = Composite.allBodies(engine.world);
        for (const body of allBodies) {
          if (!body.label || body.label.indexOf("__wall_") === 0) {
            continue;
          }
          ctx.save();
          ctx.fillStyle = "#e2e8f0";
          ctx.font = "11px ui-monospace, monospace";
          ctx.fillText(body.label, body.position.x + 6, body.position.y - 6);
          ctx.restore();
        }
      });
    })();
  </script>
</body>
</html>
"""

        html = (
            template
            .replace("__VERSION__", self.version)
            .replace("__BODY_COUNT__", str(len(render_bodies)))
            .replace("__WORLD_W__", str(WORLD_W))
            .replace("__WORLD_H__", str(WORLD_H))
            .replace("__PAUSED__", "true" if is_paused else "false")
            .replace("__GRAVITY_JSON__", json.dumps({"x": grav_x, "y": grav_y}, ensure_ascii=False))
            .replace("__TIME_SCALE__", json.dumps(time_scale, ensure_ascii=False))
            .replace("__BODIES_JSON__", json.dumps(render_bodies, ensure_ascii=False))
        )

        self._handle.update(self._token, html)

    def _update_body_count(self):
        count = len(self._handle.query_objects({"type": BODY_TYPE}))
        self._handle.set_envvar("physics.body_count", str(count))

    def _send_command(self, cmd: Dict[str, Any]):
        self._handle.emit("command", {"cmd": cmd})

    def _body_id(self, label: str):
        return f"physics::body::{label}"

    def _get_body(self, label: str):
        return self._handle.get_object(self._body_id(label))

    def _is_paused(self):
        return self._handle.get_envvar("physics.is_paused") == "true"

    def _get_float_env(self, key: str, fallback: float):
        raw = self._handle.get_envvar(key)
        try:
            return float(raw)
        except Exception:
            return fallback

    @staticmethod
    def _to_float(value: Any, fallback: Optional[float]) -> Optional[float]:
        try:
            return float(value)
        except Exception:
            return fallback

    @staticmethod
    def _clamp(value: float, lo: float, hi: float):
        return max(lo, min(hi, value))


default = Plugin()
