"""
config.py — runtime configuration for the Sentinel AI agent platform.

Backend: MySQL only. Connection is read from environment variables so no
credentials live in code:

    export SENTINEL_MYSQL_HOST=localhost
    export SENTINEL_MYSQL_PORT=3306
    export SENTINEL_MYSQL_USER=root
    export SENTINEL_MYSQL_PASSWORD=yourpassword
    export SENTINEL_MYSQL_DB=sentinel

Load the data first (once):  mysql -u root -p < sentinel_mysql.sql

Optional LLM (richer NLG briefs / RAG answers). Off by default => fully on-prem,
deterministic, no API key required.
    export SENTINEL_USE_LLM=1
    export ANTHROPIC_API_KEY=sk-...
"""
import os

BACKEND = "mysql"   # MySQL only (kept as a label for status/UX)

MYSQL = {
    "host":     os.getenv("SENTINEL_MYSQL_HOST", "localhost"),
    "port": int(os.getenv("SENTINEL_MYSQL_PORT", "3306")),
    "user":     os.getenv("SENTINEL_MYSQL_USER", "root"),
    "password": os.getenv("SENTINEL_MYSQL_PASSWORD", "root"),
    "database": os.getenv("SENTINEL_MYSQL_DB", "sentinel"),
}

USE_LLM = os.getenv("SENTINEL_USE_LLM", "0") == "1"
LLM_MODEL = os.getenv("SENTINEL_LLM_MODEL", "claude-sonnet-4-6")

# Alert thresholds (Slide 7 OUTPUT rules) — tunable in one place
THRESHOLDS = {
    "finrisk_alert_score":       7.0,
    "finrisk_qoq_worsen":        2.0,
    "crar_regulatory_floor":     9.0,
    "audit_repeat_critical":     2,
    "composite_critical":        8.0,
    "composite_high":            6.0,
    "composite_medium":          3.5,
}
