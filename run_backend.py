#!/usr/bin/env python3
"""
run_backend.py — start the Sentinel backend + serve the frontend.

Tries the FastAPI server (uvicorn) first; if FastAPI/uvicorn aren't installed,
falls back to the zero-dependency stdlib server. Both expose the same API and
serve frontend/.

  python3 run_backend.py --port 8000 --interval 3600
"""
import argparse, os, sys

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8000)
    ap.add_argument("--interval", type=int, default=3600)
    args = ap.parse_args()
    os.environ.setdefault("SENTINEL_SCAN_INTERVAL", str(args.interval))
    try:
        import uvicorn  # noqa
        print(f"Starting FastAPI backend on http://localhost:{args.port}")
        uvicorn.run("backend.app:app", host="0.0.0.0", port=args.port, reload=False)
    except ImportError:
        print("FastAPI/uvicorn not installed — using the stdlib dev server.")
        sys.argv = ["dev_server", "--port", str(args.port), "--interval", str(args.interval)]
        from backend.dev_server import main as dev_main
        dev_main()

if __name__ == "__main__":
    main()
