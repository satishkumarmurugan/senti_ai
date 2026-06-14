"""
rag.py — Retrieval-Augmented Q&A over the supervisory evidence (the
explainability / "ask the evidence" layer of the Supervisor Dashboard).

Design goals
  * On-prem, zero-dependency by default: a pure-Python BM25 retriever — no
    network, no pip installs. (Slide / Tech-Vision: long-term knowledge in a
    queryable store; here a lexical index, swappable for a vector DB.)
  * Grounded: every answer is assembled ONLY from retrieved documents and each
    claim cites the source doc id. Nothing is invented.
  * The knowledge base is built from THREE layers:
      1. live agent evidence  (per-institution findings, correlations, scores)
      2. raw facts from the six source tables (financials, frauds, incidents...)
      3. regulatory grounding (CRAR floor, SMA bands, CERT-In rule, agent roles)
  * Optional upgrades (auto-detected, never required):
      - SENTINEL_USE_LLM=1  -> Claude writes the final natural-language answer
        strictly from the retrieved context.
      - a vector retriever can replace BM25 (see VectorRetriever stub).
"""
import re, math, json, os
from collections import Counter
from . import config
from .tools import (list_entities, xbrl_get_ratios, cfr_get_frauds,
                    cfr_fraud_clusters, csir_get_incidents, daksh_audit_summary,
                    crilc_red_flagged, cims_compliance_summary)

# ---------------------------------------------------------------------------
# tokenisation
# ---------------------------------------------------------------------------
_STOP = set("the a an and or of to in for on is are was were be as at by with "
            "this that these those it its their has have had from "
            "what why how which who when where does do did is are".split())
_TOK = re.compile(r"[a-z0-9]+(?:\.[0-9]+)?")

def tokenize(text):
    return [t for t in _TOK.findall(text.lower()) if t not in _STOP and len(t) > 1]


# ---------------------------------------------------------------------------
# regulatory grounding knowledge (general, well-established facts)
# ---------------------------------------------------------------------------
GROUNDING = [
    ("reg:crar", "CRAR (Capital to Risk-weighted Assets Ratio) measures a bank's "
     "capital adequacy. The RBI regulatory minimum floor is 9%. A CRAR below 9% "
     "indicates a capital shortfall and can trigger Prompt Corrective Action (PCA)."),
    ("reg:sma", "SMA (Special Mention Account) flags incipient stress before an "
     "account turns NPA. SMA-0 is 1-30 days overdue, SMA-1 is 31-60 days, SMA-2 "
     "is 61-90 days. Beyond 90 days the account becomes a Non-Performing Asset. "
     "Sudden SMA-2 movement can also indicate concealment of a problem loan."),
    ("reg:npa", "NPA (Non-Performing Asset) classifications are Substandard, "
     "Doubtful and Loss, each carrying progressively higher provisioning."),
    ("reg:certin", "Under the CERT-In directive, regulated entities must report a "
     "cyber security incident within 6 hours of detection. Missing this window is "
     "a compliance lapse."),
    ("reg:crilc", "CRILC (Central Repository of Information on Large Credits) "
     "collects data on credit exposures of Rs 5 crore and above, including SMA "
     "classification and red-flagged accounts."),
    ("reg:cfr", "CFR (Central Fraud Registry) records frauds of Rs 1 lakh and "
     "above reported by regulated entities, including the perpetrator and any "
     "implicated third party."),
    ("reg:iba", "The IBA third-party debarment list names valuers, auditors and "
     "advisors barred for malpractice. A debarred third party recurring across "
     "fraud cases is a strong cluster signal."),
    ("reg:bands", "Sentinel composite risk bands: Critical >= 8, High >= 6, "
     "Medium >= 3.5, otherwise Low (0-10 scale)."),
    ("reg:finrisk", "The Financial Risk agent reads XBRL and CIMS to score capital "
     "erosion (CRAR), NIM compression and rising slippages over four quarters with "
     "peer benchmarking; it alerts if the stress score exceeds 7 or CRAR worsens "
     "by more than 2 points quarter-on-quarter."),
    ("reg:fraud", "The Fraud agent reads CFR and CRILC to detect fraud clusters "
     "across institutions sharing a common third party, and SMA-2 concealment."),
    ("reg:cyber", "The Cyber agent reads CSIR to score incidents by severity, "
     "recurrence and 6-hour SLA adherence, escalating on any Critical breach."),
    ("reg:audit", "The Audit agent reads DAKSH inspection findings, tracking ATR "
     "closure and escalating on repeat critical findings in consecutive inspections."),
    ("reg:compliance", "The Compliance agent reads CIMS submission records for "
     "timeliness, data-quality flags and persistent non-filing."),
]


# ---------------------------------------------------------------------------
# knowledge base builder
# ---------------------------------------------------------------------------
class KnowledgeBase:
    def __init__(self):
        self.docs = []     # each: {id, type, entity_id, entity_name, text}

    def _add(self, doc_id, dtype, text, entity_id=None, entity_name=None):
        self.docs.append({"id": doc_id, "type": dtype, "entity_id": entity_id,
                          "entity_name": entity_name, "text": text})

    def build(self, orchestrator_results=None):
        """Assemble the corpus. If orchestrator_results is None, run the agents."""
        # 1) regulatory grounding
        for gid, text in GROUNDING:
            self._add(gid, "grounding", text)

        # 2) live agent evidence (run orchestrator read-only if not supplied)
        if orchestrator_results is None:
            from .orchestrator import Orchestrator
            orchestrator_results = Orchestrator().run(list_entities(),
                                                      write_back=False, make_briefs=False)
        for r in orchestrator_results:
            ent = r["entity"]; eid = ent["entity_id"]; name = ent["entity_name"]
            s = r["score_row"]
            self._add(f"risk:{eid}", "risk_summary", text=(
                f"{name} ({ent['entity_type']}, {ent['regional_office']}) has a "
                f"Sentinel composite risk of {s['composite_score']}/10, band {s['risk_band']}. "
                f"Domain scores — Financial {s['fin_score']}, Fraud {s['fraud_score']}, "
                f"Cyber {s['cyber_score']}, Audit {s['audit_score']}, "
                f"Compliance {s['compliance_score']}. Key drivers: {s['top_drivers']}."),
                entity_id=eid, entity_name=name)
            # per-agent findings
            for agent_name, sig in r["signals"].items():
                for i, f in enumerate(sig["findings"]):
                    self._add(f"ev:{eid}:{agent_name}:{i}", "evidence",
                              text=f"{name} — {agent_name} ({sig['level']}, "
                                   f"score {sig['score']}): {f}",
                              entity_id=eid, entity_name=name)
            # correlations
            for i, c in enumerate(r["cot"]["correlation"]):
                self._add(f"corr:{eid}:{i}", "correlation",
                          text=f"{name} — cross-domain correlation: {c}",
                          entity_id=eid, entity_name=name)

        # 3) raw facts from the six sources (compact, queryable sentences)
        for ent in list_entities():
            eid, name = ent["entity_id"], ent["entity_name"]
            fin = xbrl_get_ratios(eid)
            if fin:
                self._add(f"fact:fin:{eid}", "fact",
                          text=(f"{name} latest financials ({fin['reporting_period']}): "
                                f"CRAR {fin['crar_pct']}%, Tier-1 {fin['tier1_pct']}%, "
                                f"GNPA {fin['gnpa_pct']}%, NNPA {fin['nnpa_pct']}%, "
                                f"NIM {fin['nim_pct']}%, LCR {fin['lcr_pct']}%, "
                                f"net profit Rs {fin['net_profit_cr']} cr."),
                          entity_id=eid, entity_name=name)
            frauds = cfr_get_frauds(eid)
            if frauds:
                total = sum(f["amount_lakh"] for f in frauds)
                tps = sorted({f["third_party"] for f in frauds if f["third_party"]})
                self._add(f"fact:fraud:{eid}", "fact",
                          text=(f"{name} has {len(frauds)} CFR fraud record(s) totalling "
                                f"Rs {total:.0f} lakh. Implicated third parties: "
                                f"{', '.join(tps) if tps else 'none'}."),
                          entity_id=eid, entity_name=name)
            inc = csir_get_incidents(eid)
            if inc:
                crit = [i["incident_type"] for i in inc if i["severity"] == "Critical"]
                self._add(f"fact:cyber:{eid}", "fact",
                          text=(f"{name} has {len(inc)} CSIR cyber incident(s); "
                                f"critical: {', '.join(crit) if crit else 'none'}."),
                          entity_id=eid, entity_name=name)
            rf = crilc_red_flagged(eid)
            if rf:
                self._add(f"fact:crilc:{eid}", "fact",
                          text=(f"{name} has {len(rf)} red-flagged CRILC account(s): "
                                f"{', '.join(sorted({x['borrower_name'] for x in rf}))}."),
                          entity_id=eid, entity_name=name)

        # 4) cross-institution fraud clusters
        for i, c in enumerate(cfr_fraud_clusters(min_institutions=2)):
            tag = " (IBA-debarred)" if c["iba_debarred"] else ""
            self._add(f"cluster:{i}", "cluster",
                      text=(f"Fraud cluster: third party '{c['third_party']}'{tag} is "
                            f"implicated in {c['n_frauds']} frauds across "
                            f"{c['n_institutions']} institutions, totalling "
                            f"Rs {c['total_lakh']} lakh."))
        return self

    # persistence (so a dashboard/API can load without rebuilding)
    def save(self, path="./sentinel_rag_corpus.json"):
        json.dump(self.docs, open(path, "w"), indent=2)
        return path

    @classmethod
    def load(cls, path="./sentinel_rag_corpus.json"):
        kb = cls(); kb.docs = json.load(open(path)); return kb


# ---------------------------------------------------------------------------
# BM25 retriever (pure python)
# ---------------------------------------------------------------------------
class BM25Retriever:
    def __init__(self, docs, k1=1.5, b=0.75):
        self.docs = docs
        self.k1, self.b = k1, b
        self.toks = [tokenize(d["text"]) for d in docs]
        self.dl = [len(t) for t in self.toks]
        self.avgdl = (sum(self.dl) / len(self.dl)) if self.dl else 0
        self.tf = [Counter(t) for t in self.toks]
        df = Counter()
        for t in self.toks:
            df.update(set(t))
        N = len(docs)
        self.idf = {w: math.log(1 + (N - n + 0.5) / (n + 0.5)) for w, n in df.items()}

    def _score(self, q, i):
        s = 0.0
        for w in q:
            if w not in self.tf[i]:
                continue
            f = self.tf[i][w]
            denom = f + self.k1 * (1 - self.b + self.b * self.dl[i] / (self.avgdl or 1))
            s += self.idf.get(w, 0) * f * (self.k1 + 1) / denom
        return s

    def search(self, query, k=6, candidate_idx=None):
        q = tokenize(query)
        idxs = candidate_idx if candidate_idx is not None else range(len(self.docs))
        scored = [(self._score(q, i), i) for i in idxs]
        scored = [(s, i) for s, i in scored if s > 0]
        scored.sort(reverse=True)
        return [(self.docs[i], s) for s, i in scored[:k]]


class VectorRetriever:
    """Optional production retriever. If sentence-transformers + a vector store
    are installed you can embed `kb.docs` here and do ANN search. Falls back to
    BM25 otherwise. Stub kept intentionally simple."""
    def __init__(self, docs):
        self.fallback = BM25Retriever(docs)
        self.ready = False
        # In production: load embedding model, build/connect vector index here.
    def search(self, query, k=6, candidate_idx=None):
        return self.fallback.search(query, k, candidate_idx)


# ---------------------------------------------------------------------------
# RAG engine
# ---------------------------------------------------------------------------
class RagEngine:
    def __init__(self, kb=None, retriever=None):
        self.kb = kb or KnowledgeBase().build()
        self.retriever = retriever or BM25Retriever(self.kb.docs)
        # entity-name lookup for query focusing
        self._names = {d["entity_name"]: d["entity_id"]
                       for d in self.kb.docs if d["entity_name"]}

    def _detect_entity(self, question):
        ql = question.lower()
        best = None
        for name, eid in self._names.items():
            # match full name or a distinctive leading word (e.g. "Meridian")
            if name.lower() in ql or name.split()[0].lower() in ql:
                if best is None or len(name) > len(best[0]):
                    best = (name, eid)
        return best  # (name, eid) or None

    def answer(self, question, k=6):
        ent = self._detect_entity(question)
        candidate_idx = None
        if ent:
            eid = ent[1]
            candidate_idx = [i for i, d in enumerate(self.kb.docs)
                             if d["entity_id"] == eid or d["type"] in ("grounding", "cluster")]
        hits = self.retriever.search(question, k=k, candidate_idx=candidate_idx)
        if not hits:
            return {"answer": "I couldn't find supporting evidence for that question "
                              "in the supervisory knowledge base.", "sources": [],
                    "used_llm": False}
        if config.USE_LLM:
            ans = self._llm_answer(question, hits)
            used = ans is not None
            if used:
                return {"answer": ans, "sources": self._fmt_sources(hits), "used_llm": True}
        return {"answer": self._synthesize(question, ent, hits),
                "sources": self._fmt_sources(hits), "used_llm": False}

    def _fmt_sources(self, hits):
        return [{"id": d["id"], "type": d["type"], "score": round(s, 2),
                 "text": d["text"]} for d, s in hits]

    def _synthesize(self, question, ent, hits):
        """Deterministic, grounded answer assembled from retrieved docs."""
        lines = []
        # lead with the entity's risk summary if present
        if ent:
            summ = next((d for d, _ in hits if d["type"] == "risk_summary"), None)
            if summ is None:
                summ = next((d for d in self.kb.docs
                             if d["type"] == "risk_summary" and d["entity_id"] == ent[1]), None)
            if summ:
                lines.append(summ["text"])
        lines.append("Supporting evidence:")
        seen = set()
        for d, _ in hits:
            if d["type"] == "risk_summary":
                continue
            if d["id"] in seen:
                continue
            seen.add(d["id"])
            lines.append(f"  - {d['text']}  [{d['id']}]")
        return "\n".join(lines)

    def _llm_answer(self, question, hits):
        try:
            import anthropic
            ctx = "\n".join(f"[{d['id']}] {d['text']}" for d, _ in hits)
            client = anthropic.Anthropic()
            msg = client.messages.create(
                model=config.LLM_MODEL, max_tokens=500,
                system=("You answer a supervisory officer's question using ONLY the "
                        "context provided. Cite the [doc_id] for each claim. If the "
                        "context is insufficient, say so. Do not invent numbers."),
                messages=[{"role": "user",
                           "content": f"Question: {question}\n\nContext:\n{ctx}"}])
            return "".join(b.text for b in msg.content if getattr(b, "type", "") == "text")
        except Exception:
            return None
