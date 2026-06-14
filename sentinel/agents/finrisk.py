"""
Financial Risk Agent  (Slide 7)
DATA IN : CIMS financial returns, XBRL capital adequacy, liquidity, NIM trends
LOGIC   : deteriorating CRAR, NIM compression, rising slippages; 4-qtr trend;
          peer benchmarking
OUTPUT  : financial stress score 0-10; ALERT if score > 7 or worsens > 2 pts QoQ
"""
from .base import BaseAgent, AgentResult, clamp
from .. import config


class FinancialRiskAgent(BaseAgent):
    name = "FinRisk"
    DATA_IN = "CIMS financial returns, XBRL capital adequacy, liquidity coverage, NIM trends"
    LOGIC = "Detects deteriorating CRAR, NIM compression, rising slippages. Trend analysis over 4 quarters. Peer benchmarking."
    OUTPUT_RULE = "Financial stress score (0-10). Alert if score > 7 or worsens > 2 pts quarter-on-quarter."
    SOURCES = ['XBRL','CIMS','Anomaly API']
    allowed_tools = ["xbrl_get_ratios", "xbrl_get_trend", "xbrl_peer_benchmark",
                     "anomaly_financial", "cims_compliance_summary"]

    def _assess(self, entity, ctx):
        eid = entity["entity_id"]
        w = ctx["domain"]["weights"]
        r = self.tools.call("xbrl_get_ratios", entity_id=eid)
        trend = ctx["rag"].get("trend_4q") or self.tools.call("xbrl_get_trend", entity_id=eid, n=4)
        peer = ctx["rag"].get("peer_benchmark")
        anom = self.tools.call("anomaly_financial", entity_id=eid)
        findings, cot = [], []

        if not r:
            return AgentResult(self.name, eid, 0, "NO DATA", ["No XBRL filing found"], [])

        # --- component sub-scores (each 0-10) ---
        crar_s = clamp((11.0 - r["crar_pct"]) / 5.0 * 10)      # 6%->10, 11%->0
        gnpa_s = clamp((r["gnpa_pct"] - 4.0) / 10.0 * 10)      # 4%->0, 14%->10
        nim_s  = clamp((3.0 - r["nim_pct"]) / 1.5 * 10)        # 3.0->0, 1.5->10

        # 4-quarter trend: QoQ change in CRAR (newest minus previous)
        qoq = 0.0
        if len(trend) >= 2:
            qoq = trend[0]["crar_pct"] - trend[1]["crar_pct"]   # negative => worsening
        trend_s = clamp((-qoq) / 2.0 * 10)                      # -2pts QoQ => 10

        score = (w["crar"] * crar_s + w["gnpa"] * gnpa_s +
                 w["nim"] * nim_s + w["trend"] * trend_s)

        cot.append(f"CRAR {r['crar_pct']}% (sub {crar_s:.1f}), "
                   f"GNPA {r['gnpa_pct']}% (sub {gnpa_s:.1f}), "
                   f"NIM {r['nim_pct']}% (sub {nim_s:.1f}), QoQ CRAR {qoq:+.2f}pts.")

        if r["crar_pct"] < config.THRESHOLDS["crar_regulatory_floor"]:
            findings.append(f"CRAR {r['crar_pct']}% is BELOW the 9% regulatory floor")
        if r["gnpa_pct"] > 10:
            findings.append(f"GNPA elevated at {r['gnpa_pct']}%")
        if r.get("net_profit_cr") is not None and r["net_profit_cr"] < 0:
            findings.append(f"Quarterly loss of Rs {r['net_profit_cr']} cr")
        # peer benchmarking
        if peer and peer.get("median_crar") is not None:
            if r["crar_pct"] < peer["median_crar"] - 1:
                findings.append(f"CRAR below peer median ({peer['median_crar']}% for "
                                f"{entity['entity_type']})")
                cot.append("Underperforms peer cohort on capital.")
        # anomaly service
        if anom.get("anomaly"):
            findings.append(f"SPC anomaly: CRAR z={anom['crar_zscore']}, "
                            f"GNPA slope {anom['gnpa_slope_per_qtr']}/qtr")

        # --- OUTPUT rule (Slide 7) ---
        worsen = (-qoq) > config.THRESHOLDS["finrisk_qoq_worsen"]
        if score > config.THRESHOLDS["finrisk_alert_score"] or worsen:
            level = "ALERT"
            cot.append(f"ALERT: score {score:.1f} > 7" if score > 7
                       else f"ALERT: CRAR worsened {-qoq:.2f}pts QoQ (> 2).")
        elif score >= 4:
            level = "WATCH"
        else:
            level = "OK"
        return AgentResult(self.name, eid, score, level, findings, cot)
