"""
Cyber Risk Agent  (Slide 7)
DATA IN : CSIR incident reports, DAKSH cyber compliance, CERT-In feeds
LOGIC   : severity-weighted incident scoring; recurrence pattern detection;
          correlation of cyber breach with unusual transaction surges
OUTPUT  : cyber resilience score; immediate escalation for critical breaches

Note: the cyber<->transaction-surge correlation needs fraud data too; to keep
least-privilege clean, this agent scores incidents and RAISES the critical-breach
flag, and the orchestrator performs the cross-domain cyber x fraud correlation.
"""
from .base import BaseAgent, AgentResult, clamp


class CyberRiskAgent(BaseAgent):
    name = "Cyber"
    DATA_IN = "CSIR incident reports, DAKSH cyber compliance data, CERT-IN feeds"
    LOGIC = "Severity-weighted incident scoring. Recurrence pattern detection. Correlation of cyber breach with unusual transaction surges."
    OUTPUT_RULE = "Cyber resilience score. Immediate escalation for critical infrastructure breaches."
    SOURCES = ['CSIR','DAKSH']
    allowed_tools = ["csir_get_incidents", "csir_severity_profile"]

    def _assess(self, entity, ctx):
        eid = entity["entity_id"]
        w = ctx["domain"]["weights"]
        prof = self.tools.call("csir_severity_profile", entity_id=eid)
        incidents = self.tools.call("csir_get_incidents", entity_id=eid)
        findings, cot = [], []

        if not prof or not prof["incidents"]:
            return AgentResult(self.name, eid, 0, "OK", ["No cyber incidents reported"], [])

        crit, high, med = prof["critical"] or 0, prof["high"] or 0, prof["medium"] or 0
        severity_s  = clamp(crit * 4.0 + high * 2.0 + med * 0.7)
        recurrence_s = clamp(prof["incidents"] * 0.8)
        met = prof["met_6h_sla"] or 0
        sla_s = clamp((1 - met / prof["incidents"]) * 10)

        score = w["severity"] * severity_s + w["recurrence"] * recurrence_s + w["sla"] * sla_s
        cot.append(f"{prof['incidents']} incidents (crit {crit}, high {high}); "
                   f"avg downtime {prof['avg_downtime_h']}h; 6h-SLA met {met}/{prof['incidents']}.")

        if crit:
            crit_types = ", ".join(sorted({i["incident_type"] for i in incidents
                                           if i["severity"] == "Critical"}))
            findings.append(f"CRITICAL cyber incident(s): {crit_types}")
        if prof["incidents"] >= 3:
            findings.append(f"Recurring incidents: {prof['incidents']} in the window")
        if met < prof["incidents"]:
            findings.append(f"Missed CERT-In 6-hour notice on {prof['incidents']-met} incident(s)")

        level = "ALERT" if crit else ("WATCH" if score >= 4 else "OK")
        return AgentResult(self.name, eid, score, level, findings, cot)
