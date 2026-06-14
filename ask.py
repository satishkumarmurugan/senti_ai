#!/usr/bin/env python3
"""
ask.py — ask the supervisory evidence in plain English.

  # one-shot
  python3 ask.py "Why is Meridian rated Critical?"

  # interactive
  python3 ask.py

The first run builds the knowledge base (runs the agents once) and caches it to
sentinel_rag_corpus.json. Pass --rebuild to refresh after data changes.
Set SENTINEL_USE_LLM=1 (+ ANTHROPIC_API_KEY) for natural-language answers;
otherwise answers are deterministic and grounded with [doc_id] citations.
"""
import sys, os
from sentinel.rag import KnowledgeBase, RagEngine
from sentinel import config

CORPUS = "./sentinel_rag_corpus.json"

SAMPLES = [
    "Why is Meridian rated Critical?",
    "Which institutions share a fraudulent third party?",
    "What evidence links a cyber breach to fraud at Trinity?",
    "What is SMA-2?",
    "Which banks have CRAR below the regulatory floor?",
]


def get_engine(rebuild=False):
    if os.path.exists(CORPUS) and not rebuild:
        kb = KnowledgeBase.load(CORPUS)
    else:
        print("Building knowledge base (running agents once)...")
        kb = KnowledgeBase().build()
        kb.save(CORPUS)
        print(f"Indexed {len(kb.docs)} documents -> {CORPUS}\n")
    return RagEngine(kb)


def show(res):
    print("\n" + res["answer"])
    if res["sources"]:
        print(f"\n  [retrieved {len(res['sources'])} sources"
              f"{' · LLM answer' if res['used_llm'] else ' · grounded template'}]")
    print("-" * 80)


def main():
    args = [a for a in sys.argv[1:] if a != "--rebuild"]
    rebuild = "--rebuild" in sys.argv
    eng = get_engine(rebuild=rebuild)
    print(f"Sentinel RAG  |  backend={config.BACKEND}  |  LLM={config.USE_LLM}")

    if args:                                  # one-shot question
        show(eng.answer(" ".join(args)))
        return

    # no question given -> run the sample set, then drop into a REPL
    print("\nSample questions:")
    for q in SAMPLES:
        print("\n>>> " + q)
        show(eng.answer(q))

    print("\nAsk your own (blank line or 'quit' to exit):")
    try:
        while True:
            q = input("\n? ").strip()
            if not q or q.lower() in ("quit", "exit"):
                break
            show(eng.answer(q))
    except (EOFError, KeyboardInterrupt):
        pass


if __name__ == "__main__":
    main()
