"""
Audit Observation Agent  (Slide 7)
DATA IN : DAKSH inspection findings, repeat non-compliances, outstanding ATRs
LOGIC   : track ATR closure rates; flag chronic repeat findings; governance flags
OUTPUT  : governance health score; escalation if repeat critical findings > 2 in
          consecutive inspections
"""
from .base import BaseAgent, AgentResult, clamp
from .. import config


class AuditObservationAgent(BaseAgent):
    name = "Audit"
    DATA_IN = "DAKSH inspection findings, repeat non-compliances, outstanding action taken reports (ATRs)"
    LOGIC = "Tracks ATR closure rates. Flags institutions with chronic repeat findings. Identifies governance red flags."
    OUTPUT_RULE = "Governance health score. Escalation if repeat critical findings > 2 in consecutive inspections."
    SOURCES = ['DAKSH']
    allowed_tools = ["daksh_audit_summary", "daksh_get_inspections"]

    def _assess(self, entity, ctx):
        eid = entity["entity_id"]
        w = ctx["domain"]["weights"]
        s = self.tools.call("daksh_audit_summary", entity_id=eid)
        findings, cot = [], []

        if not s or not s["inspections"]:
            return AgentResult(self.name, eid, 0, "NO DATA", ["No inspections on record"], [])

        critical_s   = clamp(s["critical_findings"] * 0.8)
        repeat_s     = clamp(s["repeat_findings"] * 0.7)
        overdue_s    = clamp(s["overdue_atrs"] * 2.0)
        score = w["critical"] * critical_s + w["repeat"] * repeat_s + w["overdue_atr"] * overdue_s

        cot.append(f"{s['inspections']} inspections; critical {s['critical_findings']}, "
                   f"repeat {s['repeat_findings']}, overdue ATRs {s['overdue_atrs']}, "
                   f"avg compliance {s['avg_compliance_score']}.")

        if s["overdue_atrs"]:
            findings.append(f"{s['overdue_atrs']} overdue Action-Taken-Report(s)")
        if s["critical_findings"] > 2:
            findings.append(f"{s['critical_findings']} critical findings outstanding")

        # OUTPUT rule: repeat critical findings in consecutive inspections
        if s["consecutive_repeat_critical"] >= config.THRESHOLDS["audit_repeat_critical"]:
            level = "ESCALATE"
            findings.append(f"ESCALATION: repeat critical findings across "
                            f"{s['consecutive_repeat_critical']} consecutive inspections")
            cot.append("Chronic governance failure -> escalate.")
        elif score >= 4:
            level = "WATCH"
        else:
            level = "OK"
        return AgentResult(self.name, eid, score, level, findings, cot)
