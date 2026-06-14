"""
Fraud Detection Agent  (Slide 7)
DATA IN : CFR fraud reports, CRILC SMA/red-flag accounts, IBA third-party debarment
LOGIC   : fraud clustering by geography/product/perpetrator; correlate with SMA-2
          upgrades to detect concealment
OUTPUT  : fraud risk flag per institution; cluster alerts across institutions
          sharing common 3rd parties
"""
from .base import BaseAgent, AgentResult, clamp


class FraudDetectionAgent(BaseAgent):
    name = "Fraud"
    DATA_IN = "CFR fraud reports, CRILC SMA/red-flag accounts, IBA third-party debarment list"
    LOGIC = "Identifies fraud clustering by geography, product, and perpetrator. Correlates with SMA-2 upgrades to detect concealment."
    OUTPUT_RULE = "Fraud risk flag per institution. Cluster alerts across institutions sharing common 3rd parties."
    SOURCES = ['CFR','CRILC','IBA']
    allowed_tools = ["cfr_get_frauds", "cfr_fraud_clusters", "cfr_concealment_links",
                     "iba_is_debarred", "crilc_red_flagged"]

    def _assess(self, entity, ctx):
        eid = entity["entity_id"]
        w = ctx["domain"]["weights"]
        frauds = self.tools.call("cfr_get_frauds", entity_id=eid)
        clusters = self.tools.call("cfr_fraud_clusters", min_institutions=2)
        concealment = self.tools.call("cfr_concealment_links", entity_id=eid)
        findings, cot = [], []

        # --- own fraud exposure ---
        total_lakh = sum(f["amount_lakh"] for f in frauds)
        own_s = clamp(len(frauds) * 1.2 + total_lakh / 500.0)
        if frauds:
            cot.append(f"{len(frauds)} frauds totalling Rs {total_lakh:.0f} lakh.")

        # --- cluster linkage: which of my third parties span multiple institutions ---
        my_tps = {f["third_party"] for f in frauds if f["third_party"]}
        cluster_s, cluster_hits = 0.0, []
        for c in clusters:
            if c["third_party"] in my_tps:
                cluster_hits.append(c)
                bump = c["n_institutions"] * 1.5 + (3 if c["iba_debarred"] else 0)
                cluster_s = max(cluster_s, clamp(bump))
        for c in cluster_hits:
            tag = " [IBA-DEBARRED]" if c["iba_debarred"] else ""
            findings.append(f"CLUSTER: '{c['third_party']}' implicated across "
                            f"{c['n_institutions']} institutions "
                            f"(Rs {c['total_lakh']} lakh){tag}")
            cot.append(f"Shared third party {c['third_party']} -> cross-institution cluster.")

        # --- concealment: fraud borrower also red-flagged/SMA in CRILC ---
        concealment_s = 0.0
        if concealment:
            concealment_s = 8.0
            for k in concealment:
                findings.append(f"CONCEALMENT: borrower {k['borrower_id']} is "
                                f"{k['asset_classification']} & red-flagged in CRILC "
                                f"while carrying a Rs {k['amount_lakh']} lakh fraud")
            cot.append("Fraud overlaps a red-flagged CRILC account -> possible concealment.")

        score = w["own_frauds"] * own_s + w["cluster"] * cluster_s + w["concealment"] * concealment_s

        if cluster_hits or concealment:
            level = "ALERT"
        elif frauds:
            level = "WATCH"
        else:
            level = "OK"
            findings.append("No frauds on record")
        return AgentResult(self.name, eid, score, level, findings, cot)
