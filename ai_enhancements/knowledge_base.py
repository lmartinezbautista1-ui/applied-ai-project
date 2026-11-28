"""Knowledge base for PawPal+ RAG.

Contains curated care-guidance documents (multiple sources: general care,
species-specific, and health/safety) as plain-text chunks with metadata.
The retriever scores these with a TF-IDF style weighting plus phrase bonuses.
"""

from typing import Dict, List

# Each document: id, source (provenance), title, text.
KNOWLEDGE_DOCS: List[Dict[str, str]] = [
    {
        "id": "kb-general-001",
        "source": "PawPal Care Handbook (internal)",
        "title": "Daily feeding routine for dogs and cats",
        "text": (
            "Feed adult dogs twice a day, morning and evening, at consistent "
            "times. Adult cats prefer smaller, more frequent meals, typically "
            "two to four feedings per day. Always provide fresh water. Avoid "
            "feeding right before vigorous exercise to reduce bloat risk, "
            "especially for large deep-chested dog breeds."
        ),
    },
    {
        "id": "kb-general-002",
        "source": "PawPal Care Handbook (internal)",
        "title": "Exercise and enrichment",
        "text": (
            "Dogs need daily walks whose length scales with breed and age: "
            "30 to 60 minutes for most adults. Cats benefit from two or three "
            "short interactive play sessions per day using wand toys. Mental "
            "enrichment such as puzzle feeders reduces destructive behavior "
            "in both species."
        ),
    },
    {
        "id": "kb-safety-001",
        "source": "Vet Safety Notes (veterinary source)",
        "title": "Medication timing and safety",
        "text": (
            "Give medication at the same time every day to keep blood levels "
            "stable, and never double a dose after a missed one. If a "
            "medication must be given with food, schedule it immediately "
            "after a feeding task. Keep a written log of every dose given. "
            "Contact a veterinarian before changing any medication schedule."
        ),
    },
    {
        "id": "kb-safety-002",
        "source": "Vet Safety Notes (veterinary source)",
        "title": "When to escalate to a veterinarian",
        "text": (
            "Contact a veterinarian urgently for refusal to eat over 24 "
            "hours, repeated vomiting, sudden lethargy, difficulty breathing, "
            "or known ingestion of toxic foods such as chocolate, grapes, "
            "onions or xylitol. A scheduling assistant is not a diagnostic "
            "tool and cannot replace professional advice."
        ),
    },
    {
        "id": "kb-dog-001",
        "source": "Breed Guide: Dogs (internal)",
        "title": "Golden Retriever care notes",
        "text": (
            "Golden retrievers are high-energy sporting dogs that need at "
            "least one hour of exercise daily and are prone to weight gain, "
            "so measure food rather than free-feeding. Their double coat "
            "needs brushing several times per week, increasing to daily "
            "during spring and fall shedding seasons."
        ),
    },
    {
        "id": "kb-cat-001",
        "source": "Breed Guide: Cats (internal)",
        "title": "Siamese cat care notes",
        "text": (
            "Siamese cats are vocal, social and intelligent; they need daily "
            "interactive play and companionship, and may become stressed when "
            "left alone all day. Short-haired coats need only weekly brushing. "
            "Provide scratching posts and vertical perches for enrichment."
        ),
    },
    {
        "id": "kb-groom-001",
        "source": "PawPal Care Handbook (internal)",
        "title": "Grooming schedules",
        "text": (
            "Brush dogs with medium or long coats two to three times per week "
            "and trim nails every three to four weeks. Cats usually self-"
            "groom, so weekly brushing is enough for short coats; trim claws "
            "every two to three weeks. Introduce grooming gradually with "
            "treats so it stays a low-stress task."
        ),
    },
]


def _tokenize(text: str) -> List[str]:
    """Lowercase word tokens, dropping a tiny stopword list."""
    stops = {"the", "a", "an", "and", "or", "to", "of", "in", "for", "is",
             "are", "with", "at", "on", "by", "so", "it", "be", "as"}
    return [t for t in "".join(c if c.isalnum() else " " for c in text.lower()).split()
            if t not in stops]


class Retriever:
    """TF-IDF style retriever over KNOWLEDGE_DOCS with optional source filter."""

    def __init__(self, docs: List[Dict[str, str]] = None):
        self.docs = docs if docs is not None else KNOWLEDGE_DOCS
        # Document frequency for IDF: number of docs containing each token.
        self._df: Dict[str, int] = {}
        self._doc_tokens: List[List[str]] = []
        for doc in self.docs:
            tokens = _tokenize(doc["title"] + " " + doc["title"] + " " + doc["text"])
            self._doc_tokens.append(tokens)
            for token in set(tokens):
                self._df[token] = self._df.get(token, 0) + 1

    def _score(self, query_tokens: List[str], doc_index: int) -> float:
        doc_tokens = self._doc_tokens[doc_index]
        n_docs = max(len(self.docs), 1)
        score = 0.0
        for token in query_tokens:
            tf = doc_tokens.count(token)
            if tf == 0:
                continue
            idf = 1.0 + (n_docs / (1 + self._df.get(token, 0)))
            score += tf * idf
        # Bonus when several distinct query terms hit the same doc.
        distinct_hits = sum(1 for t in query_tokens if t in doc_tokens)
        return score + 0.5 * distinct_hits

    def retrieve(
        self,
        query: str,
        top_k: int = 2,
        min_score: float = 1.0,
        source_contains: str = None,
    ) -> List[Dict]:
        """Return the top_k docs scoring above min_score, with similarity scores.

        ``source_contains`` restricts retrieval to docs whose source field
        contains the substring (case-insensitive), e.g. 'veterinary' to use
        only the vet-safety source.
        """
        query_tokens = _tokenize(query)
        candidates = []
        for i, doc in enumerate(self.docs):
            if source_contains and source_contains.lower() not in doc["source"].lower():
                continue
            score = self._score(query_tokens, i)
            if score >= min_score:
                candidates.append((score, doc))
        candidates.sort(key=lambda pair: -pair[0])
        return [{"score": round(score, 3), **doc} for score, doc in candidates[:top_k]]
