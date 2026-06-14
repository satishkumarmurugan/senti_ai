"""
memory.py — MEMORY (Tech-Vision pillar 4).

Short-Term Memory (session): a shared "signal board" the domain agents post
their findings to during one supervisory run, plus each agent's scratch context.
Reset between runs to avoid leakage (Tech-Vision: "supports context reset").

Long-Term Memory (persistent): reusable knowledge across runs — here, the prior
composite scores per institution, so the orchestrator can see deltas over time.
Stored as a small JSON file (swap for a vector DB / table in production).
"""
import json, os, datetime


class ShortTermMemory:
    """Per-session working memory shared across agents (the signal board)."""
    def __init__(self):
        self.signal_board = {}     # entity_id -> {agent_name -> AgentResult dict}
        self.scratch = {}          # agent_name -> arbitrary working notes

    def post_signal(self, entity_id, agent_name, result):
        self.signal_board.setdefault(entity_id, {})[agent_name] = result

    def signals_for(self, entity_id):
        return self.signal_board.get(entity_id, {})

    def reset(self):
        self.signal_board.clear()
        self.scratch.clear()


class LongTermMemory:
    """Persistent reusable knowledge (prior scores). JSON-backed for the demo."""
    def __init__(self, path="./sentinel_longterm.json"):
        self.path = path
        self.data = {}
        if os.path.exists(path):
            try:
                self.data = json.load(open(path))
            except Exception:
                self.data = {}

    def prior_score(self, entity_id):
        hist = self.data.get(entity_id, [])
        return hist[-1] if hist else None

    def record_score(self, entity_id, composite, band):
        self.data.setdefault(entity_id, []).append(
            {"date": datetime.date.today().isoformat(),
             "composite": composite, "band": band})
        try:
            json.dump(self.data, open(self.path, "w"), indent=2)
        except Exception:
            pass
