# Sandbox

AI controllable simulation sandbox with pluggable worlds.

## Overview

This project provides a minimal sandbox runtime where:

- `SandboxKernel` is the single source of truth for frames, objects, env vars, renderers, and events.
- Plugins run with capability-based permissions through `CapabilityHandle`.
- AI interacts through one MCP tool: `execute(plugin, action, params)`.
- Frontend receives realtime updates over WebSocket and renders plugin HTML viewports.

## Current Status

- No plugin is auto-loaded on startup.
- Plugin loading is user driven from the frontend via **Upload Folder**.
- Physics plugin is available as `plugins/physics` (`v1.0.0`).
- Chess plugins are present in repository but not loaded by default.

## Project Structure

```text
.
|-- backend/
|   |-- kernel.py            # SandboxKernel + CapabilityHandle
|   |-- loader.py            # Python/JS plugin loader
|   |-- mcp_bridge.py        # execute bridge
|   |-- main.py              # FastAPI + WebSocket API
|   |-- mcp_server.py        # MCP stdio proxy server
|   `-- models.py            # Pydantic models
|-- frontend/
|   |-- src/
|   |   |-- App.jsx
|   |   |-- hooks/useWebSocket.js
|   |   `-- components/
|   `-- package.json
|-- plugins/
|   |-- physics/
|   |-- chess/
|   `-- chess-js/
|-- run.py                   # one-command dev startup (backend + frontend)
`-- mcp-config.json
```

## Requirements

- Python 3.10+
- Node.js 18+

## Quick Start (Full Project)

### 1. Install dependencies

Backend:

```bash
pip install -r backend/requirements.txt
```

Frontend:

```bash
cd frontend
npm install
cd ..
```

### 2. Start backend + frontend

```bash
python run.py
```

After startup:

- Frontend: `http://localhost:3000`
- Backend API: `http://localhost:8000`
- Swagger: `http://localhost:8000/docs`

## How To Use

### 1. Load a plugin

In the left panel:

- Click **Upload Folder**.
- Select one plugin folder (for example `plugins/physics`).
- The plugin appears in **Loaded Plugins** after successful upload.

Notes:

- There is no path text input anymore.
- Upload API expects folder contents and finds one `plugin.json`.

### 2. Execute actions

In Plugin Manager:

- Select a loaded plugin.
- Edit JSON params.
- Click **Execute** on an action.

### 3. Observe renderer output

Viewport panel shows:

- `viewport_id`
- `plugin_id` and plugin `version`
- live HTML rendered by plugin

## Physics Plugin 1.0.0

Path: `plugins/physics`

Implemented MCP actions:

- `spawn_body`
- `apply_force`
- `apply_impulse`
- `observe`
- `set_env`
- `destroy_body`
- `reset`

Registered env vars:

- `physics.gravity_x` (default `"0"`)
- `physics.gravity_y` (default `"9.8"`)
- `physics.time_scale` (default `"1.0"`)
- `physics.is_paused` (default `"false"`)
- `physics.body_count` (default `"0"`)

Renderer details:

- Uses Matter.js in injected HTML.
- Adds 4 built-in static world walls in `_render()` before user bodies are added.
- Walls are internal renderer objects only (not Kernel objects), so AI cannot observe or destroy them.
- Default `spawn_body.restitution` is `0.8` for visible bounce.

## MCP Server

Start MCP server:

```bash
python -m backend.mcp_server
```

`backend.mcp_server` runs in proxy mode and forwards `execute` calls to `http://127.0.0.1:8000`, so MCP and frontend share the same runtime state.

## Manual Start (Optional)

Backend:

```bash
python -m uvicorn backend.main:app --host 0.0.0.0 --port 8000
```

Frontend:

```bash
cd frontend
npm run dev
```

## Troubleshooting

- WebSocket proxy error like `ECONNABORTED` in Vite logs:
  - Frontend dev hook already defaults WS to backend `:8000` directly to reduce proxy instability.
- `npm run build` fails with `spawn EPERM`:
  - This is environment permission related (`esbuild` child process spawn), not a source-level syntax failure.
- PowerShell blocks `npm` script execution:
  - Use `npm.cmd ...` instead of `npm ...` under restricted execution policy.
