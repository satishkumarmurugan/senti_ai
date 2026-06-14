#!/usr/bin/env python3
"""
mcp_servers/server.py — Sentinel AI MCP server (Slide 8 "MCP LAYER").

Exposes the source tools over the Model Context Protocol so the agents (or any
MCP client, e.g. Claude Desktop) can invoke them as governed, sandboxed tools —
satisfying the Tech-Vision "MCP / secure connectors" pillar.

Slide 8 lists four logical MCP servers (CIMS, CRILC, CFR, DAKSH). For the demo
they are grouped into ONE process here, with each tool tagged by its source in
the docstring; splitting into four stdio processes is mechanical (filter
TOOL_REGISTRY by `server` and start one FastMCP per group).

Requires:  pip install "mcp[cli]"
Run (stdio):       python -m sentinel.mcp_servers.server
Dev inspector:     mcp dev sentinel/mcp_servers/server.py

Access is least-privilege: only registry tools are exposed, and the single
write tool (daksh_push_alert) is the only mutating endpoint.
"""
from mcp.server.fastmcp import FastMCP
from sentinel import tools as T

mcp = FastMCP("sentinel-supervisory")

# ---- CIMS / CRILC MCP Server -------------------------------------------------
@mcp.tool()
def cims_get_returns(entity_id: str):
    """CIMS: regulatory return submission records for an institution."""
    return T.cims_get_returns(entity_id)

@mcp.tool()
def cims_compliance_summary(entity_id: str):
    """CIMS: late/pending/quality summary of an institution's filings."""
    return T.cims_compliance_summary(entity_id)

@mcp.tool()
def crilc_get_exposures(entity_id: str, month: str = None):
    """CRILC: large-credit exposures with SMA/NPA classification."""
    return T.crilc_get_exposures(entity_id, month)

@mcp.tool()
def crilc_red_flagged(entity_id: str):
    """CRILC: red-flagged accounts for an institution."""
    return T.crilc_red_flagged(entity_id)

# ---- CFR MCP Server (Fraud Graph) -------------------------------------------
@mcp.tool()
def cfr_get_frauds(entity_id: str):
    """CFR: fraud declarations for an institution."""
    return T.cfr_get_frauds(entity_id)

@mcp.tool()
def cfr_fraud_clusters(min_institutions: int = 2):
    """CFR: third parties implicated in frauds across multiple institutions."""
    return T.cfr_fraud_clusters(min_institutions)

@mcp.tool()
def cfr_concealment_links(entity_id: str):
    """CFR x CRILC: fraud borrowers that are also red-flagged (concealment)."""
    return T.cfr_concealment_links(entity_id)

# ---- XBRL Parser + Anomaly --------------------------------------------------
@mcp.tool()
def xbrl_get_ratios(entity_id: str):
    """XBRL: latest-quarter statutory ratios (CRAR, GNPA, NIM, LCR ...)."""
    return T.xbrl_get_ratios(entity_id)

@mcp.tool()
def xbrl_get_trend(entity_id: str, n: int = 4):
    """XBRL: last n quarters (rolling-window RAG)."""
    return T.xbrl_get_trend(entity_id, n)

@mcp.tool()
def xbrl_peer_benchmark(entity_type: str, period_end: str = None):
    """XBRL: peer-cohort median ratios for benchmarking."""
    return T.xbrl_peer_benchmark(entity_type, period_end)

@mcp.tool()
def anomaly_financial(entity_id: str, n: int = 8):
    """Anomaly API: SPC z-score on CRAR + GNPA trend slope."""
    return T.anomaly_financial(entity_id, n)

# ---- CSIR Severity Scorer ----------------------------------------------------
@mcp.tool()
def csir_get_incidents(entity_id: str):
    """CSIR: cyber incident reports for an institution."""
    return T.csir_get_incidents(entity_id)

@mcp.tool()
def csir_severity_profile(entity_id: str):
    """CSIR: severity counts, 6h-SLA adherence, average downtime."""
    return T.csir_severity_profile(entity_id)

# ---- DAKSH MCP Server (bi-directional: read + WRITE) ------------------------
@mcp.tool()
def daksh_get_inspections(entity_id: str):
    """DAKSH: inspection findings and ATR status (read)."""
    return T.daksh_get_inspections(entity_id)

@mcp.tool()
def daksh_audit_summary(entity_id: str):
    """DAKSH: aggregated governance summary (read)."""
    return T.daksh_audit_summary(entity_id)

@mcp.tool()
def daksh_push_alert(score_row: dict):
    """DAKSH (WRITE): push a prioritised watchlist entry into the workflow."""
    return T.daksh_push_alert(score_row)

# ---- core --------------------------------------------------------------------
@mcp.tool()
def list_entities():
    """List all regulated entities."""
    return T.list_entities()


if __name__ == "__main__":
    mcp.run()    # stdio transport
