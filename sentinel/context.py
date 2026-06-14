"""
context.py — CONTEXT ENGINEERING (Slide 8 + Tech-Vision pillar 2).

Two things live here:

1. DOMAIN_CONTEXT — a domain-specific system prompt + grounding taxonomy +
   tunable thresholds/weights for each agent. (Slide 8: "Domain-specific system
   prompt per agent — FinRisk uses credit risk taxonomy, Fraud agent uses RBI
   Master Directions on Fraud as grounding knowledge".)

2. build_context() — assembles the layered context an agent reasons over:
       System  ->  Domain  ->  Task  ->  User
   and performs the "rolling-window RAG": pulls the last 4 quarters + peer
   benchmark so the agent always reasons WITH recent history as context, not on
   a single data point in isolation.
"""

SYSTEM_PROMPT = (
    "You are a specialist supervisory agent operating inside RBI's Department of "
    "Supervision. You analyse one risk domain, ground every conclusion in the "
    "evidence retrieved via tools, and output a 0-10 score with an explicit "
    "reasoning chain. You never fabricate data; if evidence is missing you say so."
)

# Per-agent domain layer: grounding + scoring knobs (kept declarative & tunable)
DOMAIN_CONTEXT = {
    "FinRisk": {
        "taxonomy": "Basel III credit-risk taxonomy: CRAR, Tier-1, NIM, slippage, LCR/NSFR.",
        "grounding": "RBI Master Circular on Prudential Norms; CRAR regulatory floor 9%.",
        "weights": {"crar": 0.40, "gnpa": 0.30, "nim": 0.15, "trend": 0.15},
    },
    "Fraud": {
        "taxonomy": "Fraud typologies: loan, cyber-enabled, KYC, off-balance-sheet.",
        "grounding": "RBI Master Directions on Frauds; IBA third-party debarment list.",
        "weights": {"own_frauds": 0.45, "cluster": 0.35, "concealment": 0.20},
    },
    "Cyber": {
        "taxonomy": "Incident classes: ransomware, data breach, DDoS, UPI/card fraud.",
        "grounding": "RBI Cyber Security Framework; CERT-In 6-hour reporting directive.",
        "weights": {"severity": 0.55, "recurrence": 0.25, "sla": 0.20},
    },
    "Audit": {
        "taxonomy": "Governance findings: critical/repeat observations, ATR closure.",
        "grounding": "RBS supervisory cycle; escalate if repeat critical findings > 2.",
        "weights": {"critical": 0.40, "repeat": 0.30, "overdue_atr": 0.30},
    },
    "Compliance": {
        "taxonomy": "Return submission timeliness, data-quality flags, penalties.",
        "grounding": "CIMS filing calendar; persistent non-filing is an adverse signal.",
        "weights": {"pending": 0.45, "late": 0.30, "quality": 0.25},
    },
}


def build_context(agent_name, entity, tools):
    """Assemble System -> Domain -> Task -> User context with rolling-window RAG."""
    domain = DOMAIN_CONTEXT[agent_name]
    rag = {}
    # rolling-window RAG: 4-quarter history + peer benchmark (financial agents)
    if agent_name in ("FinRisk", "Compliance"):
        try:
            rag["trend_4q"] = tools.call("xbrl_get_trend", entity_id=entity["entity_id"], n=4)
            rag["peer_benchmark"] = tools.call("xbrl_peer_benchmark",
                                               entity_type=entity["entity_type"])
        except Exception:
            pass
    return {
        "system": SYSTEM_PROMPT,                       # System layer
        "domain": domain,                              # Domain layer
        "task": f"Assess {agent_name} risk for {entity['entity_name']}.",  # Task layer
        "user": {"role": "Supervisory Officer", "ask": "score + evidence chain"},  # User layer
        "rag": rag,
    }
