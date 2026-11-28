"""RAG-enhanced PawPal answer generator.

Pipeline: query -> Retriever (knowledge_base.py) -> grounded template-based
answer that cites its sources. This is a deterministic, dependency-free RAG:
no LLM key required, every sentence in the answer is traceable to a retrieved
document chunk. The specialization module (specialization.py) rewrites the
raw grounded answer into a constrained tone.
"""

from typing import List, Optional

from .knowledge_base import Retriever


def generate_grounded_answer(
    query: str,
    retriever: Retriever = None,
    top_k: int = 2,
    min_score: float = 1.0,
    source_contains: Optional[str] = None,
) -> dict:
    """Answer a care question using retrieved documents only.

    Returns a dict with:
      - ``answer``: multi-sentence grounded answer text
      - ``sources``: list of {"id", "title", "source", "score"}
      - ``retrieved_count``: how many docs passed the score threshold
      - ``fallback``: True when nothing retrieved (answer says so explicitly)

    The retriever plays the role of the "care information retriever" in the
    PawPal plan-check-explain pipeline; the generator never adds facts that
    are not present in the retrieved text.
    """
    retriever = retriever or Retriever()
    hits = retriever.retrieve(
        query, top_k=top_k, min_score=min_score, source_contains=source_contains
    )

    if not hits:
        return {
            "answer": (
                "I don't have a source document covering that question, so I "
                "won't guess. Please consult a veterinarian or add a "
                "reference document to the knowledge base."
            ),
            "sources": [],
            "retrieved_count": 0,
            "fallback": True,
        }

    # First (highest-scoring) chunk drives the main guidance sentence; extra
    # chunks contribute one supporting sentence each, in score order.
    lead = hits[0]
    sentences = [
        f"Based on '{lead['title']}': {_first_sentences(lead['text'], 2)}"
    ]
    for doc in hits[1:]:
        sentences.append(f"Also relevant, '{doc['title']}': {_first_sentences(doc['text'], 1)}")

    answer = " ".join(sentences) + (
        " This is general care guidance, not veterinary advice; contact a "
        "veterinarian for medical concerns."
    )
    return {
        "answer": answer,
        "sources": [
            {"id": d["id"], "title": d["title"], "source": d["source"], "score": d["score"]}
            for d in hits
        ],
        "retrieved_count": len(hits),
        "fallback": False,
    }


def _first_sentences(text: str, count: int) -> str:
    parts = [s.strip() for s in text.replace("\n", " ").split(". ") if s.strip()]
    kept = parts[:count]
    joined = ". ".join(kept)
    return joined if joined.endswith(".") else joined + "."
