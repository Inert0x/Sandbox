"""
MCP bridge: expose one execute tool and route calls to plugins.
"""

from __future__ import annotations

import json
from typing import Any, Dict, Optional

from .kernel import SandboxKernel
from .loader import PluginLoader


class MCPBridge:
    def __init__(self, kernel: SandboxKernel, loader: PluginLoader):
        self._kernel = kernel
        self._loader = loader

    def get_execute_tool(self) -> dict:
        return {
            "name": "execute",
            "description": self._build_description(),
            "inputSchema": {
                "type": "object",
                "required": ["plugin", "action", "params"],
                "properties": {
                    "plugin": {"type": "string", "description": "Plugin id, for example chess or physics"},
                    "action": {"type": "string", "description": "Action name, for example move_piece"},
                    "params": {"type": "object", "description": "Action params. See dynamic description."},
                },
            },
        }

    def handle(self, plugin: str, action: str, params: Optional[Dict[str, Any]] = None) -> dict:
        if not plugin or not action:
            return {"ok": False, "error": "plugin and action are required"}

        if not self._loader.is_loaded(plugin):
            loaded = [p.id for p in self._loader.get_loaded()]
            loaded_text = ", ".join(loaded) if loaded else "none"
            return {"ok": False, "error": f'Plugin "{plugin}" is not loaded. Loaded: {loaded_text}'}

        return self._loader.dispatch(plugin, action, params or {})

    def get_description(self) -> str:
        return self._build_description()

    def _build_description(self) -> str:
        plugins = self._loader.get_loaded()
        envvars = self._kernel.get_envvars()
        lines = []

        lines.append("Use the execute tool to control all loaded sandbox plugins.")
        lines.append("Call format:")
        lines.append('  execute({ "plugin": "plugin_id", "action": "action_name", "params": { ... } })')
        lines.append("")

        separator = "=" * 62
        lines.append(separator)
        lines.append("# Current Environment Variables")
        lines.append(separator)
        if envvars:
            for ev in envvars:
                lines.append(f'{ev.descriptor.key} = "{ev.value}"')
                if ev.descriptor.description:
                    lines.append(f"  -> {ev.descriptor.description}")
                lines.append("")
        else:
            lines.append("(no environment variables)")
            lines.append("")

        lines.append(separator)
        lines.append("# Available Actions")
        lines.append(separator)
        lines.append("")

        if not plugins:
            lines.append("(no loaded plugins)")
            return "\n".join(lines)

        for plugin in plugins:
            lines.append(f"## Plugin: {plugin.id} ({plugin.name})")
            actions = plugin.get_mcp_actions()
            if not actions:
                lines.append("(no actions)")
                lines.append("")
                continue

            for action in actions:
                lines.append(f"### {action.name}")
                lines.append(action.description)

                input_schema = action.input_schema or {}
                if input_schema:
                    lines.append("Params:")
                    for param_name, param_schema in input_schema.items():
                        param_type = self._schema_field(param_schema, "type", "any")
                        param_description = self._schema_field(param_schema, "description", "")
                        required = "(required)" if self._schema_field(param_schema, "required", False) else "(optional)"
                        lines.append(f"  {param_name}  {param_type}  {required}  {param_description}")
                else:
                    lines.append("Params: none")

                if action.example is not None:
                    example_call = {
                        "plugin": plugin.id,
                        "action": action.name,
                        "params": action.example,
                    }
                    lines.append(f"Example: execute({json.dumps(example_call, ensure_ascii=False)})")

                lines.append("")

        return "\n".join(lines)

    @staticmethod
    def _schema_field(schema_obj: Any, field: str, default: Any) -> Any:
        if isinstance(schema_obj, dict):
            return schema_obj.get(field, default)
        return getattr(schema_obj, field, default)
