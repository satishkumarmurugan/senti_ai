"""
services.py — application/service layer.

Wraps the `sentinel` core library (agents, orchestrator, RAG) behind a small set
of functions the API transport calls. Owns the background Scheduler that
re-scans on an interval and keeps an in-memory snapshot, so API requests never
touch the database directly — they read the latest snapshot.

Both transports (backend/app.py = FastAPI, backend/dev_server.py = stdlib) call
THESE functions, so there is one implementation of the logic.
"""
import threading, time, datetime
from sentinel.tools import list_entities, get_entity
from sentinel.orchestrator import Orchestrator
from sentinel.rag import KnowledgeBase, RagEngine


def _now():
    return datetime.datetime.now().replace(microsecond=0)


def build_snapshot(write_back=True, make_briefs=True):
    """Run the five agents + orchestrator over every entity; return (snapshot, results)."""
    entities = list_entities()
    orch = Orchestrator()
    results = orch.run(entities, write_back=write_back, make_briefs=make_briefs)
    counts = {"Critical": 0, "High": 0, "Medium": 0, "Low": 0}
    watchlist, detail = [], {}
    for rank, r in enumerate(results, 1):
        s, e = r["score_row"], r["entity"]
        counts[s["risk_band"]] = counts.get(s["risk_band"], 0) + 1
        watchlist.append({
            "rank": rank, "entity_id": e["entity_id"], "entity_name": e["entity_name"],
            "entity_type": e["entity_type"], "regional_office": e["regional_office"],
            "composite": s["composite_score"], "band": s["risk_band"],
            "fin": s["fin_score"], "fraud": s["fraud_score"], "cyber": s["cyber_score"],
            "audit": s["audit_score"], "compliance": s["compliance_score"],
        })
        detail[e["entity_id"]] = {"entity": e, "score_row": s, "cot": r["cot"],
                                  "signals": r["signals"], "brief": r.get("brief", "")}
    snapshot = {"generated_at": _now().isoformat(sep=" "), "total": len(results),
                "counts": counts, "watchlist": watchlist, "detail": detail,
                "tool_calls": len(orch.audit_log)}
    return snapshot, results


def run_entity_trace(entity_id):
    """On-demand traced run of the five agents over ONE entity (Agent Runner)."""
    ent = get_entity(entity_id)
    if not ent:
        return None
    return Orchestrator().assess_entity_traced(ent)


class Scheduler:
    """Refreshes the snapshot every `interval_sec` on a background thread."""
    def __init__(self, interval_sec=3600, write_back=True, make_briefs=True):
        self.interval = max(10, int(interval_sec))
        self.write_back = write_back
        self.make_briefs = make_briefs
        self.snapshot = None
        self.rag = None
        self.last_run = None
        self.next_run = None
        self.running = False
        self._thread = None
        self._stop = threading.Event()
        self._manual = threading.Event()
        self._first = threading.Event()
        self._lock = threading.Lock()

    def refresh(self):
        snap, results = build_snapshot(self.write_back, self.make_briefs)
        rag = RagEngine(KnowledgeBase().build(orchestrator_results=results))
        with self._lock:
            self.snapshot, self.rag = snap, rag
            self.last_run = _now()
            self.next_run = self.last_run + datetime.timedelta(seconds=self.interval)
        self._first.set()

    def _loop(self):
        while not self._stop.is_set():
            try:
                self.refresh()
            except Exception as e:
                print(f"[scheduler] refresh error: {e}")
                self._first.set()
            self._manual.clear()
            end = time.time() + self.interval
            while time.time() < end:
                if self._stop.wait(timeout=0.5):
                    return
                if self._manual.is_set():
                    break

    def start(self, block_until_ready=True):
        if self.running:
            return
        self.running = True
        self._stop.clear()
        self._thread = threading.Thread(target=self._loop, daemon=True, name="sentinel-scheduler")
        self._thread.start()
        if block_until_ready:
            self._first.wait()

    def trigger(self):
        self._manual.set()

    def set_interval(self, seconds):
        self.interval = max(10, int(seconds))
        if self.last_run:
            self.next_run = self.last_run + datetime.timedelta(seconds=self.interval)
        return self.interval

    def stop(self):
        self._stop.set()
        self.running = False

    def status(self):
        with self._lock:
            snap = self.snapshot
            return {
                "running": self.running, "interval_sec": self.interval,
                "last_run": self.last_run.isoformat(sep=" ") if self.last_run else None,
                "next_run": self.next_run.isoformat(sep=" ") if self.next_run else None,
                "generated_at": snap["generated_at"] if snap else None,
                "total": snap["total"] if snap else 0,
                "counts": snap["counts"] if snap else {},
            }


# ---- module-level singleton shared by both transports ----
_SCHED = None

def start_scheduler(interval_sec=3600, write_back=True, block_until_ready=True):
    global _SCHED
    if _SCHED is None:
        _SCHED = Scheduler(interval_sec=interval_sec, write_back=write_back)
        _SCHED.start(block_until_ready=block_until_ready)
    return _SCHED

def scheduler():
    if _SCHED is None:
        raise RuntimeError("scheduler not started")
    return _SCHED

# ---- thin accessors the API routes call ----
def status():
    return scheduler().status()

def watchlist():
    snap = scheduler().snapshot or {}
    return {"generated_at": snap.get("generated_at"), "watchlist": snap.get("watchlist", [])}

def entities():
    wl = (scheduler().snapshot or {}).get("watchlist", [])
    items = sorted(({"entity_id": w["entity_id"], "entity_name": w["entity_name"],
                     "entity_type": w["entity_type"], "band": w["band"]} for w in wl),
                   key=lambda x: x["entity_name"])
    return {"entities": items}

def entity(entity_id):
    return (scheduler().snapshot or {}).get("detail", {}).get(entity_id)

def ask(question):
    rag = scheduler().rag
    if not rag:
        return None
    return rag.answer(question)

def run_trace(entity_id):
    return run_entity_trace(entity_id)

def refresh():
    scheduler().trigger()
    return {"queued": True, **scheduler().status()}

def set_interval(seconds):
    scheduler().set_interval(seconds)
    return scheduler().status()
