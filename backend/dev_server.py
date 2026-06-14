"""
dev_server.py — zero-dependency backend (Python stdlib only).

A drop-in alternative to the FastAPI app for environments where you can't (or
don't want to) install FastAPI/uvicorn. Serves the SAME /api/* endpoints (via
backend.services) and the SAME frontend/ static files. On-prem friendly.

Run:  python -m backend.dev_server --port 8000 --interval 3600
"""
import argparse, json, os, mimetypes
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs
from . import services

FRONTEND = os.path.normpath(os.path.join(os.path.dirname(__file__), "..", "frontend"))


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _json(self, code, body):
        data = json.dumps(body).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def _static(self, path):
        rel = path.lstrip("/") or "index.html"
        full = os.path.normpath(os.path.join(FRONTEND, rel))
        if not full.startswith(FRONTEND) or not os.path.isfile(full):
            full = os.path.join(FRONTEND, "index.html")     # SPA fallback
        ctype = mimetypes.guess_type(full)[0] or "application/octet-stream"
        if full.endswith(".js"):
            ctype = "text/javascript"
        with open(full, "rb") as f:
            data = f.read()
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_OPTIONS(self):
        self.send_response(204)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET,POST,OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.end_headers()

    def do_GET(self):
        u = urlparse(self.path)
        if u.path == "/api/status":     return self._json(200, services.status())
        if u.path == "/api/watchlist":  return self._json(200, services.watchlist())
        if u.path == "/api/entities":   return self._json(200, services.entities())
        if u.path == "/api/entity":
            eid = (parse_qs(u.query).get("id") or [""])[0]
            d = services.entity(eid)
            return self._json(200 if d else 404, d or {"error": "unknown entity"})
        return self._static(u.path)

    def do_POST(self):
        u = urlparse(self.path)
        n = int(self.headers.get("Content-Length", 0))
        try:
            payload = json.loads(self.rfile.read(n) or b"{}") if n else {}
        except Exception:
            payload = {}
        if u.path == "/api/ask":
            q = (payload.get("question") or "").strip()
            if not q:           return self._json(400, {"error": "empty question"})
            res = services.ask(q)
            return self._json(200 if res is not None else 503, res or {"error": "warming up"})
        if u.path == "/api/run":
            eid = (payload.get("entity_id") or "").strip()
            if not eid:         return self._json(400, {"error": "entity_id required"})
            t = services.run_trace(eid)
            return self._json(200 if t else 404, t or {"error": "unknown entity"})
        if u.path == "/api/refresh":    return self._json(202, services.refresh())
        if u.path == "/api/interval":
            s = int(payload.get("seconds") or 0)
            if s < 10:          return self._json(400, {"error": "min interval 10s"})
            return self._json(200, services.set_interval(s))
        return self._json(404, {"error": "not found"})


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8000)
    ap.add_argument("--interval", type=int, default=3600)
    ap.add_argument("--no-writeback", action="store_true")
    args = ap.parse_args()
    print(f"Starting scheduler (interval {args.interval}s) — running first scan...")
    services.start_scheduler(interval_sec=args.interval, write_back=not args.no_writeback)
    print(f"First scan complete. Serving on http://localhost:{args.port}\n")
    srv = ThreadingHTTPServer(("0.0.0.0", args.port), Handler)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down...")
    finally:
        services.scheduler().stop()


if __name__ == "__main__":
    main()
