"""
tools.py — the TOOLS layer (Slide 8: "Engineering: Tools, Context & MCP").

Each function is a tool an agent can invoke. They are grouped by the Slide-8
tool / MCP server they belong to. The TOOL_REGISTRY at the bottom records, for
every tool: which MCP server exposes it, its access scope (read | write), a
parameter schema, and a description — this is what enforces least-privilege
(each agent is handed an allow-list of tool names; nothing else is callable).

All data access goes through db.get_db(); the same code path serves SQLite or
MySQL. No raw string interpolation — every query uses bound parameters.
"""
import statistics
from .db import get_db
from . import config

# ---------------------------------------------------------------------------
# reference data: IBA third-party debarment list (Slide 7 Fraud agent input).
# In production this would be its own table/feed; kept inline for the demo.
# ---------------------------------------------------------------------------
IBA_DEBARRED = {
    "Sterling Valuers Pvt Ltd": {"since": "2025-09-01", "reason": "Collusive over-valuation"},
    "Crestline Legal & Advisory": {"since": "2026-01-15", "reason": "False legal opinions"},
}

# ===========================================================================
# XBRL Parser Tool  — structured extraction of capital/liquidity/income ratios
# ===========================================================================
def xbrl_get_ratios(entity_id):
    rows = get_db().query("""
        SELECT reporting_period, period_end, crar_pct, tier1_pct, gnpa_pct, nnpa_pct,
               nim_pct, lcr_pct, nsfr_pct, cd_ratio_pct, roa_pct, net_profit_cr
        FROM xbrl_financials WHERE entity_id = :eid
        ORDER BY period_end DESC LIMIT 1
    """, {"eid": entity_id})
    return rows[0] if rows else None

def xbrl_get_trend(entity_id, n=4):
    """Rolling-window: last n quarters (Slide 8 rolling-window RAG)."""
    return get_db().query("""
        SELECT reporting_period, period_end, crar_pct, gnpa_pct, nnpa_pct, nim_pct,
               lcr_pct, net_profit_cr
        FROM xbrl_financials WHERE entity_id = :eid
        ORDER BY period_end DESC LIMIT :n
    """, {"eid": entity_id, "n": n})

def xbrl_peer_benchmark(entity_type, period_end=None):
    """Peer benchmarking (Slide 7 FinRisk LOGIC): median ratios for the cohort."""
    if period_end is None:
        latest = get_db().query("SELECT MAX(period_end) AS p FROM xbrl_financials")
        period_end = latest[0]["p"]
    rows = get_db().query("""
        SELECT f.crar_pct, f.gnpa_pct, f.nim_pct
        FROM xbrl_financials f JOIN regulated_entities e USING(entity_id)
        WHERE e.entity_type = :et AND f.period_end = :pe
    """, {"et": entity_type, "pe": period_end})
    def med(k): return round(statistics.median([r[k] for r in rows]), 2) if rows else None
    return {"period_end": period_end, "n_peers": len(rows),
            "median_crar": med("crar_pct"), "median_gnpa": med("gnpa_pct"),
            "median_nim": med("nim_pct")}

# ===========================================================================
# CIMS / CRILC MCP Connector  — regulatory returns + large-credit pulls
# ===========================================================================
def cims_get_returns(entity_id):
    return get_db().query("""
        SELECT reporting_period, return_type, due_date, submission_date,
               submission_status, days_late, data_quality_flag
        FROM cims_returns WHERE entity_id = :eid ORDER BY due_date DESC
    """, {"eid": entity_id})

def cims_compliance_summary(entity_id):
    rows = get_db().query("""
        SELECT
          COUNT(*) AS total,
          SUM(CASE WHEN submission_status='Late'    THEN 1 ELSE 0 END) AS late,
          SUM(CASE WHEN submission_status='Pending' THEN 1 ELSE 0 END) AS pending,
          SUM(CASE WHEN data_quality_flag='Major Issues' THEN 1 ELSE 0 END) AS major_quality
        FROM cims_returns WHERE entity_id = :eid
    """, {"eid": entity_id})
    return rows[0] if rows else None

def crilc_get_exposures(entity_id, month=None):
    if month:
        return get_db().query("""
            SELECT borrower_id, borrower_name, exposure_cr, asset_classification,
                   red_flagged, rfa_date, provision_cr
            FROM crilc_exposures WHERE entity_id = :eid AND reporting_month = :m
            ORDER BY exposure_cr DESC
        """, {"eid": entity_id, "m": month})
    # latest month available for this entity
    return get_db().query("""
        SELECT borrower_id, borrower_name, exposure_cr, asset_classification,
               red_flagged, rfa_date, provision_cr, reporting_month
        FROM crilc_exposures WHERE entity_id = :eid
          AND reporting_month = (SELECT MAX(reporting_month) FROM crilc_exposures
                                 WHERE entity_id = :eid)
        ORDER BY exposure_cr DESC
    """, {"eid": entity_id})

def crilc_red_flagged(entity_id):
    return get_db().query("""
        SELECT DISTINCT borrower_id, borrower_name, asset_classification, rfa_date
        FROM crilc_exposures WHERE entity_id = :eid AND red_flagged = 1
    """, {"eid": entity_id})

# ===========================================================================
# CFR Fraud Graph Tool  — cluster / entity-linkage analysis across institutions
# ===========================================================================
def cfr_get_frauds(entity_id):
    return get_db().query("""
        SELECT fraud_id, fraud_date, amount_lakh, fraud_category, perpetrator_type,
               third_party, borrower_id, modus_operandi, status
        FROM cfr_frauds WHERE entity_id = :eid ORDER BY fraud_date DESC
    """, {"eid": entity_id})

def cfr_fraud_clusters(min_institutions=2):
    """Graph view: third parties implicated across multiple institutions."""
    rows = get_db().query("""
        SELECT f.third_party,
               COUNT(*) AS n_frauds,
               COUNT(DISTINCT f.entity_id) AS n_institutions,
               ROUND(SUM(f.amount_lakh),1) AS total_lakh
        FROM cfr_frauds f
        WHERE f.third_party IS NOT NULL
        GROUP BY f.third_party
        HAVING COUNT(DISTINCT f.entity_id) >= :k
        ORDER BY n_institutions DESC, total_lakh DESC
    """, {"k": min_institutions})
    for r in rows:
        info = IBA_DEBARRED.get(r["third_party"])
        r["iba_debarred"] = bool(info)
        r["iba_reason"] = info["reason"] if info else None
    return rows

def cfr_concealment_links(entity_id):
    """Concealment signal (Slide 7): a fraud borrower that is ALSO red-flagged /
       SMA in CRILC for the same institution."""
    return get_db().query("""
        SELECT f.borrower_id, f.amount_lakh, f.modus_operandi,
               cr.asset_classification, cr.red_flagged
        FROM cfr_frauds f
        JOIN crilc_exposures cr
          ON cr.entity_id = f.entity_id AND cr.borrower_id = f.borrower_id
        WHERE f.entity_id = :eid AND f.borrower_id IS NOT NULL AND cr.red_flagged = 1
        GROUP BY f.borrower_id, f.amount_lakh, f.modus_operandi,
                 cr.asset_classification, cr.red_flagged
    """, {"eid": entity_id})

def iba_is_debarred(third_party):
    info = IBA_DEBARRED.get(third_party)
    return {"third_party": third_party, "debarred": bool(info), **(info or {})}

# ===========================================================================
# CSIR Severity Scorer  — incident classification + severity profile
# ===========================================================================
def csir_get_incidents(entity_id):
    return get_db().query("""
        SELECT incident_id, incident_datetime, incident_type, severity,
               affected_systems, notice_within_6h, downtime_hours, status
        FROM csir_incidents WHERE entity_id = :eid ORDER BY incident_datetime DESC
    """, {"eid": entity_id})

def csir_severity_profile(entity_id):
    rows = get_db().query("""
        SELECT
          COUNT(*) AS incidents,
          SUM(CASE WHEN severity='Critical' THEN 1 ELSE 0 END) AS critical,
          SUM(CASE WHEN severity='High'     THEN 1 ELSE 0 END) AS high,
          SUM(CASE WHEN severity='Medium'   THEN 1 ELSE 0 END) AS medium,
          SUM(notice_within_6h) AS met_6h_sla,
          ROUND(AVG(downtime_hours),1) AS avg_downtime_h
        FROM csir_incidents WHERE entity_id = :eid
    """, {"eid": entity_id})
    return rows[0] if rows else None

# ===========================================================================
# DAKSH MCP Server (bi-directional): read inspections, WRITE alerts
# ===========================================================================
def daksh_get_inspections(entity_id):
    return get_db().query("""
        SELECT inspection_id, inspection_type, inspection_date, findings_total,
               findings_critical, repeat_findings, atr_due_date, atr_status,
               compliance_score
        FROM daksh_inspections WHERE entity_id = :eid ORDER BY inspection_date DESC
    """, {"eid": entity_id})

def daksh_audit_summary(entity_id):
    insp = daksh_get_inspections(entity_id)
    overdue = sum(1 for i in insp if i["atr_status"] == "Overdue")
    crit = sum(i["findings_critical"] for i in insp)
    repeat = sum(i["repeat_findings"] for i in insp)
    # consecutive inspections (newest-first) both carrying critical+repeat findings
    consec = 0
    for i in insp:
        if i["findings_critical"] > 0 and i["repeat_findings"] > 0:
            consec += 1
        else:
            break
    avg_cscore = round(statistics.mean([i["compliance_score"] for i in insp]), 1) if insp else None
    return {"inspections": len(insp), "critical_findings": crit, "repeat_findings": repeat,
            "overdue_atrs": overdue, "consecutive_repeat_critical": consec,
            "avg_compliance_score": avg_cscore}

def daksh_push_alert(score_row):
    """WRITE path (the only read/write tool). Upserts the orchestrator's
       composite result into sentinel_risk_scores — i.e. pushes the prioritised
       watchlist entry back into the supervisory workflow."""
    db = get_db()
    # one row per institution: clear any prior score for this entity first
    db.execute("DELETE FROM sentinel_risk_scores WHERE entity_id = :entity_id",
               {"entity_id": score_row["entity_id"]})
    db.execute("""
        INSERT INTO sentinel_risk_scores
          (score_id, entity_id, as_of_date, fin_score, fraud_score, cyber_score,
           audit_score, compliance_score, composite_score, risk_band, top_drivers)
        VALUES (:score_id, :entity_id, :as_of_date, :fin_score, :fraud_score,
                :cyber_score, :audit_score, :compliance_score, :composite_score,
                :risk_band, :top_drivers)
    """, score_row)
    return {"written": score_row["score_id"], "band": score_row["risk_band"]}

# ===========================================================================
# Anomaly Detection API  — SPC (statistical process control) + trend slope
# ===========================================================================
def anomaly_financial(entity_id, n=8):
    """z-score of latest CRAR vs its own history + GNPA trend slope.
       A lightweight stand-in for the Slide-8 SPC/ML anomaly service."""
    rows = get_db().query("""
        SELECT period_end, crar_pct, gnpa_pct FROM xbrl_financials
        WHERE entity_id = :eid ORDER BY period_end ASC
    """, {"eid": entity_id})
    if len(rows) < 3:
        return {"enough_data": False}
    crar = [r["crar_pct"] for r in rows]
    gnpa = [r["gnpa_pct"] for r in rows]
    mean, sd = statistics.mean(crar[:-1]), (statistics.pstdev(crar[:-1]) or 1e-6)
    crar_z = round((crar[-1] - mean) / sd, 2)
    # simple slope of GNPA over the window
    k = len(gnpa); xs = list(range(k))
    xbar, ybar = statistics.mean(xs), statistics.mean(gnpa)
    slope = sum((x - xbar) * (y - ybar) for x, y in zip(xs, gnpa)) / \
            sum((x - xbar) ** 2 for x in xs)
    return {"enough_data": True, "crar_latest": crar[-1], "crar_zscore": crar_z,
            "gnpa_slope_per_qtr": round(slope, 3),
            "anomaly": crar_z < -1.5 or slope > 0.8}

# ===========================================================================
# NLG Report Generator  — risk score + evidence chain -> plain-English brief
# ===========================================================================
def nlg_brief(entity_name, composite, band, drivers, evidence_lines):
    """Deterministic template by default; optional LLM polish if SENTINEL_USE_LLM=1."""
    bullet = "\n".join(f"  - {ln}" for ln in evidence_lines)
    brief = (f"SUPERVISORY BRIEF — {entity_name}\n"
             f"Composite risk: {composite}/10  ({band})\n"
             f"Key drivers: {drivers}\n"
             f"Evidence chain:\n{bullet}\n")
    if config.USE_LLM:
        brief = _llm_polish(brief)
    return brief

def _llm_polish(text):
    try:
        import anthropic
        client = anthropic.Anthropic()
        msg = client.messages.create(
            model=config.LLM_MODEL, max_tokens=400,
            system=("You are an RBI supervisory analyst. Rewrite the brief into a "
                    "crisp, formal paragraph for a senior officer. Keep all facts; "
                    "add no new numbers."),
            messages=[{"role": "user", "content": text}])
        return "".join(b.text for b in msg.content if getattr(b, "type", "") == "text")
    except Exception as e:                # never let NLG break the pipeline
        return text + f"\n[NLG ran in template mode: {e}]"

# ---------------------------------------------------------------------------
# entity helpers
# ---------------------------------------------------------------------------
def list_entities():
    return get_db().query("""
        SELECT entity_id, entity_name, entity_type, regional_office, asset_size_cr
        FROM regulated_entities ORDER BY entity_id
    """)

def get_entity(entity_id):
    rows = get_db().query("SELECT * FROM regulated_entities WHERE entity_id = :eid",
                          {"eid": entity_id})
    return rows[0] if rows else None

# ===========================================================================
# TOOL REGISTRY  — least-privilege: maps tool -> MCP server, scope, schema.
# Agents receive an allow-list of tool NAMES; the registry is the gatekeeper.
# ===========================================================================
TOOL_REGISTRY = {
    # XBRL Parser Tool
    "xbrl_get_ratios":      {"fn": xbrl_get_ratios,      "server": "XBRL",  "scope": "read",  "args": ["entity_id"]},
    "xbrl_get_trend":       {"fn": xbrl_get_trend,       "server": "XBRL",  "scope": "read",  "args": ["entity_id", "n"]},
    "xbrl_peer_benchmark":  {"fn": xbrl_peer_benchmark,  "server": "XBRL",  "scope": "read",  "args": ["entity_type", "period_end"]},
    # CIMS / CRILC MCP Connector
    "cims_get_returns":         {"fn": cims_get_returns,         "server": "CIMS",  "scope": "read", "args": ["entity_id"]},
    "cims_compliance_summary":  {"fn": cims_compliance_summary,  "server": "CIMS",  "scope": "read", "args": ["entity_id"]},
    "crilc_get_exposures":      {"fn": crilc_get_exposures,      "server": "CRILC", "scope": "read", "args": ["entity_id", "month"]},
    "crilc_red_flagged":        {"fn": crilc_red_flagged,        "server": "CRILC", "scope": "read", "args": ["entity_id"]},
    # CFR Fraud Graph Tool
    "cfr_get_frauds":        {"fn": cfr_get_frauds,        "server": "CFR", "scope": "read", "args": ["entity_id"]},
    "cfr_fraud_clusters":    {"fn": cfr_fraud_clusters,    "server": "CFR", "scope": "read", "args": ["min_institutions"]},
    "cfr_concealment_links": {"fn": cfr_concealment_links, "server": "CFR", "scope": "read", "args": ["entity_id"]},
    "iba_is_debarred":       {"fn": iba_is_debarred,       "server": "CFR", "scope": "read", "args": ["third_party"]},
    # CSIR Severity Scorer
    "csir_get_incidents":    {"fn": csir_get_incidents,    "server": "CSIR", "scope": "read", "args": ["entity_id"]},
    "csir_severity_profile": {"fn": csir_severity_profile, "server": "CSIR", "scope": "read", "args": ["entity_id"]},
    # DAKSH MCP Server (bi-directional)
    "daksh_get_inspections": {"fn": daksh_get_inspections, "server": "DAKSH", "scope": "read",  "args": ["entity_id"]},
    "daksh_audit_summary":   {"fn": daksh_audit_summary,   "server": "DAKSH", "scope": "read",  "args": ["entity_id"]},
    "daksh_push_alert":      {"fn": daksh_push_alert,      "server": "DAKSH", "scope": "write", "args": ["score_row"]},
    # Anomaly Detection API
    "anomaly_financial":     {"fn": anomaly_financial,     "server": "ANOMALY", "scope": "read", "args": ["entity_id", "n"]},
    # NLG Report Generator
    "nlg_brief":             {"fn": nlg_brief,             "server": "NLG", "scope": "read", "args": ["entity_name", "composite", "band", "drivers", "evidence_lines"]},
    # entity helpers
    "list_entities":         {"fn": list_entities,         "server": "CORE", "scope": "read", "args": []},
    "get_entity":            {"fn": get_entity,            "server": "CORE", "scope": "read", "args": ["entity_id"]},
}
