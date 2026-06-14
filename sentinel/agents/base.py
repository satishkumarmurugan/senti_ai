"""
agents/base.py — common machinery for every Slide-7 domain agent.

An agent is constructed with an ALLOW-LIST of tool names (least-privilege). It
builds its layered context (context.build_context), runs its domain LOGIC in
_assess(), and returns a structured result that it also posts to the shared
short-term memory signal board for the orchestrator to correlate.
"""
from ..toolclient import LocalToolClient
from ..context import build_context


def clamp(v, lo=0.0, hi=10.0):
    return max(lo, min(hi, v))


class AgentResult(dict):
    """A plain dict with a fixed shape (keeps it JSON-serialisable for the UI)."""
    def __init__(self, agent, entity_id, score, level, findings, cot):
        super().__init__(agent=agent, entity_id=entity_id, score=round(score, 1),
                         level=level, findings=findings, cot=cot)


class BaseAgent:
    name = "Base"
    allowed_tools = []          # least-privilege allow-list (tool names)
    allow_write = False
    # Slide-7 metadata (overridden per agent) — surfaced in the Agent Runner UI
    DATA_IN = ""
    LOGIC = ""
    OUTPUT_RULE = ""
    SOURCES = []

    def __init__(self, audit_log=None):
        self.tools = LocalToolClient(self.allowed_tools,
                                     allow_write=self.allow_write,
                                     audit_log=audit_log)

    def assess(self, entity, stm=None):
        ctx = build_context(self.name, entity, self.tools)
        result = self._assess(entity, ctx)
        if stm is not None:
            stm.post_signal(entity["entity_id"], self.name, result)
        return result

    # subclasses implement this and return an AgentResult
    def _assess(self, entity, ctx):
        raise NotImplementedError
