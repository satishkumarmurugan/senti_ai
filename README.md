# Sentinel AI — Multi-Agent Supervisory Platform

A three-tier application: a **core library** of supervisory agents, a **backend
API server**, and a **web frontend**. Five domain agents + an orchestrator read a
six-source **MySQL** database, correlate signals across domains, and produce a
prioritised, explainable risk watchlist — with a live dashboard, an Agent Runner,
a scheduler, and an ask-the-evidence RAG layer. Built from **Slide 7** (agents)
and **Slide 8** (tools, MCP, context engineering).

```
sentinel_ai/
  sentinel/      core library  — agents, tools, orchestrator, RAG, MCP server
  backend/       API server    — FastAPI app (+ stdlib fallback), services, scheduler
  frontend/      web client     — modular HTML/CSS/JS (no build step)
  run_backend.py launcher       — starts backend + serves frontend
  run_demo.py    CLI            — watchlist in the terminal
  ask.py         CLI            — RAG Q&A
  sentinel_mysql.sql            — the database (load once)
```

## 0. One-time setup

```bash
mysql -u root -p < sentinel_mysql.sql        # creates the `sentinel` database + data
pip install -r backend/requirements.txt      # fastapi, uvicorn, pymysql

export SENTINEL_MYSQL_HOST=localhost
export SENTINEL_MYSQL_PORT=3306
export SENTINEL_MYSQL_USER=root
export SENTINEL_MYSQL_PASSWORD=yourpassword
export SENTINEL_MYSQL_DB=sentinel
```

## 1. Run the server (backend + frontend)

```bash
python3 run_backend.py --port 8000 --interval 3600
```
Open **http://localhost:8000**. `run_backend.py` uses FastAPI/uvicorn if
installed, otherwise a zero-dependency stdlib server — same API, same frontend.

Explicit options:
```bash
uvicorn backend.app:app --host 0.0.0.0 --port 8000     # FastAPI directly
python3 -m backend.dev_server --port 8000              # stdlib directly
```

### The web client (two tabs)
- **Watchlist** — ranked institutions with a risk-band spine, composite score and
  per-domain bars; click a row for the reasoning, per-agent evidence and brief.
  An **Ask-the-evidence** box answers questions with cited sources.
- **Agent Runner** — pick an institution and **Run agents**. The five specialists
  fire in sequence, each showing its **Input / Logic / Output**, the tools it
  called, its reasoning, and the **next agent** called — ending in the
  orchestrator's correlation + composite.

The header has the **scheduler**: choose the scan cadence (1 min … 6 hours), watch
the next-scan countdown ring, or hit **Re-scan now**. Each scan re-runs the agents
and writes fresh composite scores to the DB; the page updates itself.

## 2. The REST API
```
GET  /api/status              scheduler state + band counts + next-scan time
GET  /api/watchlist           ranked watchlist (latest snapshot)
GET  /api/entities            institutions for the runner dropdown
GET  /api/entity?id=RE0008    full drill-down for one institution
POST /api/ask     {question}  RAG answer (grounded, cited)
POST /api/run     {entity_id} traced agent-by-agent run
POST /api/refresh             queue an immediate re-scan
POST /api/interval {seconds}  change the scan cadence
```

## 3. CLI tools
```bash
python3 run_demo.py                               # terminal watchlist + drill-down
python3 ask.py "Why is Meridian rated Critical?"  # RAG Q&A
python3 -m backend.cron --once                    # one re-scan (for crontab)
python3 -m backend.cron --interval 3600           # continuous scan loop
```

## How the code maps to the deck

### Slide 7 — five domain agents (`sentinel/agents/`)
Each carries its Slide-7 `DATA_IN` / `LOGIC` / `OUTPUT_RULE` (shown in the Agent
Runner) and is least-privilege (only its `allowed_tools` are callable).

| Agent | File | OUTPUT rule |
|-------|------|-------------|
| Financial Risk | `finrisk.py` | stress 0-10; ALERT if score > 7 or CRAR worsens > 2 pts QoQ |
| Fraud Detection | `fraud.py` | cluster alerts across shared 3rd parties; SMA-2 concealment |
| Cyber Risk | `cyber.py` | severity-weighted score; escalate on Critical breach |
| Audit Observation | `audit.py` | governance score; escalate on repeat critical findings |
| Compliance Monitoring | `compliance.py` | adherence score; alert on persistent non-filers |

### Slide 8 — tools, MCP, context engineering
- **Tools** (`sentinel/tools.py`) + `TOOL_REGISTRY` (least-privilege gatekeeper).
- **MCP layer** (`sentinel/mcp_servers/server.py`, FastMCP). `pip install "mcp[cli]"`
  then `python -m sentinel.mcp_servers.server`.
- **Context engineering** (`sentinel/context.py`): per-agent domain prompt + rolling-window RAG.
- **Structured CoT** (`sentinel/orchestrator.py`): signal → correlation → hypothesis → confidence.

### Tech-Vision pillars (photo 3)
MCP → `sentinel/mcp_servers/`; Context Engineering → `sentinel/context.py`;
Tool Integration → `sentinel/toolclient.py` + `TOOL_REGISTRY`; Memory →
`sentinel/memory.py`; Orchestration → `sentinel/orchestrator.py` + `backend/services.py`.

## Notes
- MySQL 8.0+ (the queries use window functions). DB values are normalised
  (Decimal→float, dates→str) in `sentinel/db.py`.
- Frontend talks to the same origin by default; to host it separately, set
  `window.SENTINEL_API_BASE` before `app.js` loads (CORS is enabled on the backend).
- LLM-written briefs/answers: `export SENTINEL_USE_LLM=1` + `ANTHROPIC_API_KEY`.
