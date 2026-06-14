#!/usr/bin/env python3
"""
run_demo.py — end-to-end Sentinel AI pipeline.

  1. loads all regulated entities
  2. runs the 5 domain agents + orchestrator over each
  3. writes composite scores back via the DAKSH Alert Pusher
  4. prints the prioritised supervisory WATCHLIST
  5. drills into the top institution: per-agent signals, structured CoT,
     cross-domain correlations, and the NLG brief

Reads the MySQL `sentinel` database (see sentinel/config.py for env vars).
Run:  python3 run_demo.py
"""
from sentinel.tools import list_entities
from sentinel.orchestrator import Orchestrator
from sentinel import config


def main():
    print(f"\nSentinel AI  |  backend = {config.BACKEND}  |  LLM = {config.USE_LLM}\n")
    entities = list_entities()
    orch = Orchestrator()
    results = orch.run(entities, write_back=True, make_briefs=True)

    # ---- WATCHLIST ----
    print("=" * 86)
    print("PRIORITISED SUPERVISORY WATCHLIST")
    print("=" * 86)
    print(f"{'Rank':<5}{'Institution':<30}{'Band':<10}{'Comp':<6}"
          f"{'Fin':<5}{'Frd':<5}{'Cyb':<5}{'Aud':<5}{'Cmp':<5}")
    print("-" * 86)
    for i, r in enumerate(results, 1):
        s = r["score_row"]
        print(f"{i:<5}{r['entity']['entity_name'][:29]:<30}{s['risk_band']:<10}"
              f"{s['composite_score']:<6}{s['fin_score']:<5}{s['fraud_score']:<5}"
              f"{s['cyber_score']:<5}{s['audit_score']:<5}{s['compliance_score']:<5}")

    # ---- DRILL-DOWN on the top institution ----
    top = results[0]
    print("\n" + "=" * 86)
    print(f"DRILL-DOWN: {top['entity']['entity_name']}")
    print("=" * 86)

    print("\nStructured chain-of-thought (orchestrator):")
    cot = top["cot"]
    print("  1. SIGNAL LIST:")
    for name, v in cot["signal_list"].items():
        print(f"       {name:<11} score {v['score']:<4} [{v['level']}]")
    print("  2. CORRELATION:")
    for c in (cot["correlation"] or ["       (none)"]):
        print(f"       - {c}")
    print(f"  3. RISK HYPOTHESIS: {cot['risk_hypothesis']}")
    print(f"  4. CONFIDENCE:      {cot['confidence']}")

    print("\nPer-agent evidence:")
    for name, sig in top["signals"].items():
        print(f"  [{name}] {sig['level']} (score {sig['score']})")
        for f in sig["findings"]:
            print(f"       - {f}")

    print("\nNLG supervisory brief:")
    print("  " + top["brief"].replace("\n", "\n  "))

    # ---- audit trail summary ----
    print("=" * 86)
    print(f"Auditability: {len(orch.audit_log)} tool calls logged this run "
          f"(every agent action is traceable).")
    print("=" * 86 + "\n")


if __name__ == "__main__":
    main()
