"""
Compliance Monitoring Agent  (Slide 7)
DATA IN : CIMS regulatory return submission records, DAKSH compliance workflow,
          penalty data
LOGIC   : monitor submission timeliness, quality flags, penalty history; trend
OUTPUT  : compliance adherence score; alerts on persistent non-filers or quality
          deterioration
"""
from .base import BaseAgent, AgentResult, clamp


class ComplianceMonitoringAgent(BaseAgent):
    name = "Compliance"
    DATA_IN = "CIMS regulatory return submission records, DAKSH compliance workflow, penalty data"
    LOGIC = "Monitors submission timeliness, quality flags, and regulatory penalty history. Compliance trend analysis."
    OUTPUT_RULE = "Compliance adherence score. Alerts on persistent non-filers or quality deterioration."
    SOURCES = ['CIMS','DAKSH']
    allowed_tools = ["cims_compliance_summary", "cims_get_returns"]

    def _assess(self, entity, ctx):
        eid = entity["entity_id"]
        w = ctx["domain"]["weights"]
        s = self.tools.call("cims_compliance_summary", entity_id=eid)
        findings, cot = [], []

        if not s or not s["total"]:
            return AgentResult(self.name, eid, 0, "NO DATA", ["No CIMS returns tracked"], [])

        pending = s["pending"] or 0
        late = s["late"] or 0
        major = s["major_quality"] or 0

        pending_s = clamp(pending * 4.0)
        late_s    = clamp(late * 1.5)
        quality_s = clamp(major * 2.0)
        score = w["pending"] * pending_s + w["late"] * late_s + w["quality"] * quality_s

        cot.append(f"{s['total']} returns: late {late}, pending {pending}, "
                   f"major-quality {major}.")

        if pending:
            findings.append(f"Persistent non-filing: {pending} pending return(s)")
        if late:
            findings.append(f"{late} late submission(s)")
        if major:
            findings.append(f"{major} return(s) with major data-quality issues")

        if pending or major >= 2:
            level = "ALERT"
        elif score >= 4:
            level = "WATCH"
        else:
            level = "OK"
            if not findings:
                findings.append("Filing record clean")
        return AgentResult(self.name, eid, score, level, findings, cot)
