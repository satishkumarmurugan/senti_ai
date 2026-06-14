"""
toolclient.py — the gateway every agent uses to call tools.

Why this exists:
  * Least-privilege (Slide 8 / Tech-Vision "Tool Integration"): an agent is
    constructed with an ALLOW-LIST of tool names. Any call outside that list,
    or any WRITE call from a read-only agent, raises PermissionError.
  * Auditability: every call is logged (tool, args, scope) so the orchestrator
    can attach a full tool-call trail to its decision (Tech-Vision audit trail).
  * Swappability: agents depend only on `client.call(name, **kw)`. The default
    LocalToolClient runs the in-process functions (tested here). An
    McpToolClient (see mcp_servers/) can route the same calls over a real MCP
    session with no change to agent code.
"""
from .tools import TOOL_REGISTRY


class ToolAccessError(PermissionError):
    pass


class LocalToolClient:
    def __init__(self, allowed, allow_write=False, audit_log=None):
        self.allowed = set(allowed)
        self.allow_write = allow_write
        self.audit_log = audit_log if audit_log is not None else []

    def call(self, name, **kwargs):
        if name not in TOOL_REGISTRY:
            raise ToolAccessError(f"Unknown tool: {name}")
        if name not in self.allowed:
            raise ToolAccessError(f"Tool '{name}' not in this agent's allow-list")
        spec = TOOL_REGISTRY[name]
        if spec["scope"] == "write" and not self.allow_write:
            raise ToolAccessError(f"Tool '{name}' is write-scoped; agent is read-only")
        self.audit_log.append({"tool": name, "server": spec["server"],
                               "scope": spec["scope"], "args": kwargs})
        return spec["fn"](**kwargs)
