# AI Interactions Log

> **Stretch features only.** Only fill in the sections that apply to stretch features you attempted. If you did not attempt a stretch feature, leave its section blank or delete it. This file is not required for the core project.

---

## Agent Workflow (SF7)

**What task did you give the agent?**

Extend PawPal+ with four stretch features: (1) RAG over custom care documents, (2) an agentic multi-step workflow with tool calls and saved reasoning traces, (3) specialized output (few-shot "owner tone") measurably different from the baseline, and (4) an evaluation harness that prints a pass/fail summary.

**What did the agent do?**

1. Read the existing codebase (`pawpal_system.py`, `README.md`, `model_card.md`, `main.py`) to understand the domain layer and existing plan–check–explain pipeline.
2. Created `ai_enhancements/knowledge_base.py` — 7 curated care documents from 3 distinct sources (internal handbook, veterinary safety notes, breed guides) plus a TF-IDF retriever with source filtering.
3. Created `ai_enhancements/rag.py` — grounded answer generation that cites retrieved sources and falls back explicitly ("I won't guess") when nothing is retrieved.
4. Created `ai_enhancements/agent.py` — a `PawPalAgent` that runs a PLAN → ACT (tool calls: `list_pets`, `get_daily_plan`, `check_conflicts`, `retrieve_knowledge`) → DECIDE (escalation chain) → ANSWER loop, logging every step and appending the full trace to `agent_traces.md`.
5. Created `ai_enhancements/specialization.py` — few-shot owner-tone examples, a jargon map, a deterministic rewrite, and a `token_jaccard` metric to measure baseline vs. specialized divergence.
6. Created `ai_enhancements/run_evals.py` — 13 predefined checks across RAG, agent, specialization, and the original domain layer, printing a scored pass/fail summary.
7. Ran the harness, diagnosed 2 failures, fixed them, and re-ran until 13/13 passed alongside the original 20 pytest tests.

**What did you have to verify or fix manually?**

- **Escalation logic was too broad at first:** the agent's DECIDE step escalated on *any* scheduling conflict, so a routine brushing question got the same vet-escalation treatment as a medication question. Fixed by restricting escalation to safety-relevant signals (medication/safety terms or missing knowledge); ordinary conflicts stay as surface-level warnings.
- **Specialization rewrite broke quoted titles:** the jargon map initially rewrote text inside document titles (e.g. `'Medication timing and safety'` → `'Medication timing safety'`). Fixed with a protect/restore pass around quoted titles.
- **The fallback test itself was wrong:** the first "out-of-domain" query ("quantum physics of cat purring") legitimately matched a document because it contained the token "cat" — a good reminder that eval inputs must be checked as carefully as the code. Replaced with a query that shares no vocabulary with the knowledge base.

---

## Prompt Comparison (SF11)

| | Option A | Option B |
|-|----------|----------|
| **Model / tool used** | Baseline grounded answer (`rag.py`, unconditioned template) | Specialized answer (`specialization.py`, few-shot owner tone) |
| **Prompt** | "My dog missed a dose of his medication - what should I do?" (passed straight to the retriever + generic composer) | Same query, then passed through the owner-tone rewrite constrained by 3 few-shot examples |
| **Response summary** | Formal, third-adjacent, hedged: "…never double a dose after a missed one… This is general care guidance, not veterinary advice; contact a veterinarian for medical concerns." | Same grounded facts, but jargon-free and next-step oriented: ends "Contact a vet for medical concerns." with hedges dropped, shorter sentences |
| **What was useful** | Baseline is fully source-grounded and cites `kb-safety-001` — the facts never change | Owner tone makes the safety-critical instruction ("don't double up") the salient takeaway; 25-word sentence cap keeps it scannable |
| **Problems noticed** | Reads like a pamphlet, not a helper; the hedge dilutes the key instruction | Deterministic rewrites can't paraphrase like an LLM; token-Jaccard 0.80 shows real but partial divergence |
| **Decision** | Kept as the measurable baseline | Used in the final implementation because care guidance should be actionable and plain-spoken; grounding still comes from the retriever either way |

**Which approach did you use in your final implementation and why?**

Both, in sequence: `rag.py` produces the grounded baseline, `specialization.py` rewrites it into owner tone, and `run_evals.py` measures the difference (token-Jaccard < 0.85, checked in the harness). This keeps the specialization honest — the rewrite can only constrain tone, never invent facts.

