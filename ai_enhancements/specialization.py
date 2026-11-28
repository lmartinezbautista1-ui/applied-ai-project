"""Specialization: constrained PawPal tone over baseline grounded answers.

Demonstrates measurable specialization via:
  1. Few-shot pattern examples baked into the style guide (owner tone).
  2. A deterministic rewrite function enforcing the style constraints.
  3. A numeric similarity metric (token Jaccard) so output can be compared
     against the baseline in the evaluation harness.

PawPal "owner tone" rules:
  - Address the owner as "you", never third person about the reader.
  - Lead with the single most important action (imperative).
  - Keep sentences short (<= ~25 words) and free of jargon.
  - Always end with a reassurance or a clear next step.
"""

import re
from typing import Dict, List

# Few-shot style patterns: (situation, example in PawPal owner tone).
FEW_SHOT_EXAMPLES: List[Dict[str, str]] = [
    {
        "situation": "Missed medication dose",
        "example": (
            "Give the next dose at its normal time — don't double up. "
            "Set a reminder so it doesn't slip again. You've got this."
        ),
    },
    {
        "situation": "Two tasks scheduled at the same time",
        "example": (
            "Move the walk to after the vet visit — both can't happen at 12:00. "
            "Your vet appointment keeps its slot; nothing else changes."
        ),
    },
    {
        "situation": "Busy day, low-priority task at risk",
        "example": (
            "Protect the medication and feeding times first. "
            "Brushing can slide to tomorrow if the day gets away from you."
        ),
    },
]

# Jargon -> plain-English replacement applied during the constrained rewrite.
JARGON_MAP: Dict[str, str] = {
    "veterinarian": "vet",
    "vet advice": "vet advice",  # no-op; keeps ordering explicit
    "vigorous exercise": "hard play",
    "interactive play sessions": "play sessions",
    "escalate": "check with your vet",
    "high-priority": "must-do",
    "low-priority": "nice-to-have",
}

# Phrases that should NOT be rewritten even if they contain a jargon substring
# (e.g. document titles inside quotes).
PROTECTED_PATTERNS = re.compile(r"'[^']*'\s*:?")

MAX_SENTENCE_WORDS = 25


def _split_sentences(text: str) -> List[str]:
    parts = [s.strip() for s in re.split(r"(?<=[.!?])\s+", text) if s.strip()]
    return parts


def rewrite_in_owner_tone(text: str) -> str:
    """Deterministically constrain a baseline answer into PawPal owner tone.

    Steps: replace jargon, tighten long sentences (split on clause markers),
    convert third-person phrasing to 'you', drop hedging boilerplate, and
    make sure the answer ends with a next-step sentence.
    """
    out = text
    protected: List[str] = []

    def _stash(match: re.Match) -> str:
        protected.append(match.group(0))
        return f"\x00{len(protected) - 1}\x00"

    # Protect quoted titles and their colons from jargon rewriting.
    out = PROTECTED_PATTERNS.sub(_stash, out)

    for jargon, plain in JARGON_MAP.items():
        out = re.sub(r"\b" + re.escape(jargon) + r"\b", plain, out, flags=re.IGNORECASE)

    # Fix a leading pronoun after transitive-verb rewrites ("slot in it" ->
    # "slot in the next dose"): 'slot in <it/this>' reads awkwardly.
    out = re.sub(r"slot in (it|this)\b", "slot in the next dose", out, flags=re.IGNORECASE)

    out = re.sub(r"\bthe owner\b", "you", out, flags=re.IGNORECASE)
    out = re.sub(r"\ban owner\b", "you", out, flags=re.IGNORECASE)
    out = re.sub(r"\bowners\b", "you", out, flags=re.IGNORECASE)
    # Drop generic hedges that dilute the owner tone.
    out = re.sub(r"This is general care guidance, not (?:veterinary )?advice[;.]*\s*", "", out, flags=re.IGNORECASE)

    sentences = _split_sentences(out)
    tightened = []
    for sentence in sentences:
        words = sentence.split()
        if len(words) > MAX_SENTENCE_WORDS:
            # Split at the first clause connector to shorten the sentence.
            m = re.search(r",\s(?:but|because|and|so|while|since)\s", sentence)
            if m and m.start() > 0:
                left, right = sentence[:m.start()], sentence[m.end():]
                for part in (left, right):
                    part = part.strip(" ,")
                    if part:
                        tightened.append(part[0].upper() + part[1:]
                                         if not part.endswith(".") else part)
                continue
        tightened.append(sentence)

    # Ensure a closing next-step / reassurance sentence.
    out = " ".join(tightened)
    if not out.endswith("."):
        out = out.rstrip() + "."
    last = out.rstrip()[:-1].split(". ")[-1]
    if not re.search(r"\b(vet|reminder|check|move|slide|next step|keep|you've got)\b",
                     last, re.IGNORECASE):
        out = out.rstrip() + " Check with your vet if anything here doesn't look right."
    out = re.sub(r"\s{2,}", " ", out)
    out = re.sub(r"\s+([.,;])", r"\1", out)
    out = re.sub(r"\. ([a-z])", lambda m: ". " + m.group(1).upper(), out)
    out = re.sub(r"; ([a-z])", lambda m: "; " + m.group(1).upper(), out)

    # Restore protected titles.
    def _restore(match: re.Match) -> str:
        return protected[int(match.group(1))]

    return re.sub(r"\x00(\d+)\x00", _restore, out).strip()


def apply_owner_tone(grounded: dict) -> dict:
    """Take a ``generate_grounded_answer`` result and return a specialized one."""
    specialized = dict(grounded)
    specialized["baseline_answer"] = grounded["answer"]
    specialized["answer"] = rewrite_in_owner_tone(grounded["answer"])
    specialized["tone"] = "pawpal_owner"
    return specialized


def token_jaccard(a: str, b: str) -> float:
    """Token-level Jaccard similarity in [0, 1] — used to *measure* the
    difference between baseline and specialized output."""
    toks_a = set(re.findall(r"[a-z']+", a.lower()))
    toks_b = set(re.findall(r"[a-z']+", b.lower()))
    if not toks_a or not toks_b:
        return 0.0
    return len(toks_a & toks_b) / len(toks_a | toks_b)
