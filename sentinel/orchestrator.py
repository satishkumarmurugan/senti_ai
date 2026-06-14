"""
orchestrator.py — the Planner / Orchestration Agent (Slide 2 sample flow; the
"Sentinel" core in the deck).

Runs the five domain agents, then follows the Slide-8 STRUCTURED CHAIN-OF-THOUGHT
exactly:   signal list  ->  correlation  ->  risk hypothesis  ->  confidence
before producing a composite score. It performs the cross-domain correlations
that no single agent can see (cyber-breach x fraud-surge; capital-stress x fraud
x governance), pushes the prioritised watchlist entry back via the DAKSH Alert
Pusher (write tool), generates a plain-English brief (NLG tool), and updates
long-term memory.
"""
from .toolclient import LocalToolClient
from .agents import DOMAIN_AGENTS
from .memory import ShortTermMemory, LongTermMemory
from . import config

# composite blend across the five domains (financial-supervision emphasis)
COMPOSITE_WEIGHTS = {"FinRisk": 0.30, "Fraud": 0.25, "Cyber": 0.20,
                     "Audit": 0.15, "Compliance": 0.10}


def _band(score):
    t = config.THRESHOLDS
    if score >= t["composite_critical"]: return "Critical"
    if score >= t["composite_high"]:     return "High"
    if score >= t["composite_medium"]:   return "Medium"
    return "Low"


class Orchestrator:
    def __init__(self):
        self.audit_log = []          # full cross-agent tool-call trail (auditability)
        self.agents = [A(audit_log=self.audit_log) for A in DOMAIN_AGENTS]
        # planner gets broad READ access for correlation + the single WRITE tool
        self.tools = LocalToolClient(
            allowed=["cfr_get_frauds", "csir_get_incidents", "csir_severity_profile",
                     "nlg_brief", "daksh_push_alert"],
            allow_write=True, audit_log=self.audit_log)
        self.ltm = LongTermMemory()

    # ---- cross-domain correlation (the multi-agent payoff) ----
    def _correlate(self, entity, signals):
        eid = entity["entity_id"]
        correlations, bump = [], 0.0

        cyber = signals.get("Cyber", {})
        fin = signals.get("FinRisk", {})
        fraud = signals.get("Fraud", {})
        audit = signals.get("Audit", {})

        # (1) cyber breach -> fraud surge
        if cyber.get("level") == "ALERT":
            frauds = self.tools.call("cfr_get_frauds", entity_id=eid)
            cyber_frauds = [f for f in frauds if f["fraud_category"] == "Cyber-enabled"]
            if cyber_frauds:
                amt = sum(f["amount_lakh"] for f in cyber_frauds)
                correlations.append(
                    f"Critical cyber incident correlates with {len(cyber_frauds)} "
                    f"cyber-enabled fraud(s) (Rs {amt:.0f} lakh) -> breach-to-fraud chain")
                bump += 1.0

        # (2) capital stress + fraud + governance = systemic
        if fin.get("score", 0) >= 7 and fraud.get("level") == "ALERT" and \
           audit.get("level") in ("ALERT", "ESCALATE"):
            correlations.append(
                "Capital stress + active fraud + governance failure co-occur "
                "-> systemic-risk pattern")
            bump += 1.0

        # (3) fraud cluster membership (cross-institution)
        if any("CLUSTER" in f for f in fraud.get("findings", [])):
            correlations.append("Member of a cross-institution fraud cluster (shared 3rd party)")
            bump += 0.5

        return correlations, min(bump, 2.5)

    # ---- structured CoT + composite for one entity ----
    def assess_entity(self, entity, stm):
        eid = entity["entity_id"]
        # run the five specialists
        for ag in self.agents:
            ag.assess(entity, stm)
        signals = stm.signals_for(eid)

        # STEP 1: signal list
        signal_list = {name: {"score": s["score"], "level": s["level"]}
                       for name, s in signals.items()}
        # STEP 2: correlation
        correlations, corr_bump = self._correlate(entity, signals)
        # STEP 3: risk hypothesis (composite)
        base = sum(COMPOSITE_WEIGHTS[n] * signals[n]["score"]
                   for n in COMPOSITE_WEIGHTS if n in signals)
        composite = round(min(base + corr_bump, 10.0), 1)
        band = _band(composite)
        # STEP 4: confidence — data coverage + agreement
        have = [n for n in COMPOSITE_WEIGHTS if signals.get(n, {}).get("level") not in (None, "NO DATA")]
        coverage = len(have) / len(COMPOSITE_WEIGHTS)
        alerts = sum(1 for n in have if signals[n]["level"] in ("ALERT", "ESCALATE"))
        confidence = round(0.5 * coverage + 0.5 * min(alerts / 3.0, 1.0) + (0.1 if correlations else 0), 2)
        confidence = min(confidence, 0.99)

        # drivers + evidence chain
        evidence_lines = []
        for n in sorted(signals, key=lambda k: -signals[k]["score"]):
            for f in signals[n]["findings"]:
                if signals[n]["level"] in ("ALERT", "ESCALATE", "WATCH"):
                    evidence_lines.append(f"[{n}] {f}")
        evidence_lines = evidence_lines[:6] + [f"[Correlation] {c}" for c in correlations]
        drivers = "; ".join(evidence_lines[:4]) if evidence_lines else "No material adverse signals"

        cot = {"signal_list": signal_list, "correlation": correlations,
               "risk_hypothesis": f"{band} (composite {composite}/10)",
               "confidence": confidence}

        score_row = {
            "score_id": f"SC-{eid}", "entity_id": eid, "as_of_date": "2026-06-01",
            "fin_score": signals.get("FinRisk", {}).get("score", 0),
            "fraud_score": signals.get("Fraud", {}).get("score", 0),
            "cyber_score": signals.get("Cyber", {}).get("score", 0),
            "audit_score": signals.get("Audit", {}).get("score", 0),
            "compliance_score": signals.get("Compliance", {}).get("score", 0),
            "composite_score": composite, "risk_band": band,
            "top_drivers": drivers[:300],
        }
        return {"entity": entity, "cot": cot, "score_row": score_row,
                "evidence_lines": evidence_lines, "signals": signals}

    # ---- traced single-entity run (for the Agent Runner UI) ----
    def assess_entity_traced(self, entity):
        """Run the five agents in sequence for ONE entity and return an ordered
        execution trace: who is called, its Input/Logic/Output, its reasoning,
        which tools it invoked, and which agent runs next — then the
        orchestrator's correlation + composite."""
        eid = entity["entity_id"]
        stm = ShortTermMemory()
        order = ["FinRisk", "Fraud", "Cyber", "Audit", "Compliance"]
        agent_by_name = {a.name: a for a in self.agents}

        steps = [{
            "type": "start", "title": "Planner (Orchestration) Agent",
            "text": (f"Supervisory task received for {entity['entity_name']} "
                     f"({entity['entity_type']}, {entity['regional_office']}). "
                     f"Dispatching to 5 specialist agents in sequence, then correlating."),
            "next": order[0],
        }]

        for i, name in enumerate(order):
            ag = agent_by_name[name]
            local_log = []
            ag.tools.audit_log = local_log         # capture THIS agent's tool calls
            res = ag.assess(entity, stm)
            nxt = order[i + 1] if i + 1 < len(order) else "Correlation"
            steps.append({
                "type": "agent", "name": name, "order": i + 1,
                "sources": list(ag.SOURCES),
                "data_in": ag.DATA_IN, "logic": ag.LOGIC, "output_rule": ag.OUTPUT_RULE,
                "tools_called": [{"tool": c["tool"], "server": c["server"],
                                  "scope": c["scope"]} for c in local_log],
                "reasoning": res["cot"],
                "score": res["score"], "level": res["level"], "findings": res["findings"],
                "next": nxt,
            })

        # orchestrator correlation + composite (same logic as assess_entity)
        signals = stm.signals_for(eid)
        signal_list = {n: {"score": s["score"], "level": s["level"]}
                       for n, s in signals.items()}
        correlations, corr_bump = self._correlate(entity, signals)
        base = sum(COMPOSITE_WEIGHTS[n] * signals[n]["score"]
                   for n in COMPOSITE_WEIGHTS if n in signals)
        composite = round(min(base + corr_bump, 10.0), 1)
        band = _band(composite)
        have = [n for n in COMPOSITE_WEIGHTS if signals.get(n, {}).get("level") not in (None, "NO DATA")]
        coverage = len(have) / len(COMPOSITE_WEIGHTS)
        alerts = sum(1 for n in have if signals[n]["level"] in ("ALERT", "ESCALATE"))
        confidence = min(round(0.5 * coverage + 0.5 * min(alerts / 3.0, 1.0) +
                               (0.1 if correlations else 0), 2), 0.99)

        steps.append({
            "type": "correlate", "title": "Planner (Orchestration) Agent — correlation",
            "signal_list": signal_list, "correlations": correlations,
            "weights": COMPOSITE_WEIGHTS,
            "hypothesis": f"{band} (composite {composite}/10)",
            "confidence": confidence, "composite": composite, "band": band,
            "text": ("Structured chain-of-thought: signal list -> correlation -> "
                     "risk hypothesis -> confidence."),
        })
        return {"entity": entity, "composite": composite, "band": band, "steps": steps}

    # ---- full run: score everyone, write back, rank ----
    def run(self, entities, write_back=True, make_briefs=False):
        stm = ShortTermMemory()
        results = []
        for e in entities:
            stm.reset()                                   # context reset per entity (no leakage)
            r = self.assess_entity(e, stm)
            if write_back:
                self.tools.call("daksh_push_alert", score_row=r["score_row"])
            self.ltm.record_score(e["entity_id"], r["score_row"]["composite_score"],
                                  r["score_row"]["risk_band"])
            if make_briefs:
                r["brief"] = self.tools.call(
                    "nlg_brief", entity_name=e["entity_name"],
                    composite=r["score_row"]["composite_score"],
                    band=r["score_row"]["risk_band"],
                    drivers=r["score_row"]["top_drivers"],
                    evidence_lines=r["evidence_lines"])
            results.append(r)
        results.sort(key=lambda x: -x["score_row"]["composite_score"])
        return results
