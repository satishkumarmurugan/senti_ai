"""
cron.py — standalone re-scan loop (no web server).

  python -m backend.cron --once             # single scan (for crontab)
  python -m backend.cron --interval 3600    # continuous loop
"""
import argparse, time
from . import services

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--interval", type=int, default=3600)
    ap.add_argument("--once", action="store_true")
    args = ap.parse_args()
    while True:
        snap, _ = services.build_snapshot(write_back=True, make_briefs=False)
        c = snap["counts"]
        print(f"[{snap['generated_at']}] scanned {snap['total']} — "
              f"Critical {c.get('Critical',0)}, High {c.get('High',0)} "
              f"({snap['tool_calls']} tool calls)")
        if args.once:
            break
        time.sleep(max(10, args.interval))

if __name__ == "__main__":
    main()
