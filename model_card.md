# PawPal+ Model Card

**System:** PawPal+ pet-care scheduler — tracks owners, pets, care tasks and daily plans (`pawpal_system.py`, Streamlit UI in `app.py`, CLI demo in `main.py`) plus an AI enhancement layer (`ai_enhancements/`: RAG retriever over curated care documents, a multi-step tool-calling agent, and a few-shot tone specialization).
**Scope:** Single-user scheduling and care-guidance assistant. It is a reminder/checklist tool with general care information, not a medical or safety system.


---

## 1. Limitations and biases in the system

- **Detects conflicts, never resolves them.** Overlapping tasks are flagged but all stay on the plan. If an owner ignores the warning, the system offers no recovery.
- **Priority is display-only.** A high-priority task gets no preference when tasks compete for the same time slot; the schedule is driven purely by preferred time and duration.
- **Naive time model.** Times are minutes-from-midnight with no timezone handling and no support for durations that span midnight. Malformed times (`"25:99"`, `"8am"`) are silently treated as "unscheduled" rather than surfaced as errors to the user.
- **Recurrence is minimal.** Only `daily`, `weekly` (single weekday) and `once` are modeled; unknown frequencies quietly fall back to daily behavior (covered by test, but it is a silent guess).
- **No persistence.** All state lives in memory; closing the app loses owners, pets and plans.
- **Bias in defaults.** New tasks default to `priority="medium"` and English descriptions; the demo data biases toward dogs/cats with conventional care tasks, so schedules for less common pets (reptiles, livestock with irregular feeding) are untested territory.
- **RAG knowledge base is small and curated.** Only 7 documents across 3 sources; coverage is deliberately narrow. Questions outside it trigger an explicit "I won't guess" fallback rather than an answer — safe, but sometimes unhelpfully bare. Retrieval is TF-IDF, so synonyms it hasn't seen ("puppy" vs "dog") can miss relevant documents.
- **Agent specialization is rule-based.** The owner-tone rewrite is deterministic (jargon map, sentence splitting), not generative — it cannot paraphrase fluently and occasionally produces stiff phrasing. Its grounding is only as good as the retrieved documents.
- **Escalation logic is keyword-driven.** Safety escalation triggers on terms like "medication" or "toxic"; a safety concern phrased without those words could be answered without vet-escalation framing. Conflicts are surfaced, but the agent's decision to escalate is only as good as its term list.

## 2. Misuse potential and prevention

**Could it be misused?** Modest risk, but real scenarios exist:

- *Over-reliance on reminders:* an owner might treat "task marked complete" as proof medication was actually given. The completion flag is user-entered, not verified.
- *Silent data loss:* because malformed times are swallowed as "unscheduled", a user could believe a task is scheduled when it effectively isn't.
- *Unsafe automation later:* if someone extended this to auto-rescheduling or connected it to smart feeders/locks, current behavior (conflicts shown but not resolved) would be insufficient for anything safety-relevant.

**Prevention (built in or recommended):**

- Conflicts are surfaced loudly (`WARNING:` in the CLI, `st.warning` in the UI) rather than hidden — the system refuses to pretend the schedule is clean.
- Design principle of *transparency over automation*: the human always resolves conflicts, so responsibility stays with the owner. Any future automation should keep conflicts as hard blockers, not auto-picks.
- `conflict_warnings()` and `time_bounds()` fail soft and never raise, so bad input degrades to a visible "no schedule" state instead of a crash or a wrong-but-confident plan.
- Recommended next step: stop silently discarding malformed times and report them back to the user.
- RAG fallback refuses to guess when no document matches, and every grounded answer cites its document id and source — so wrong advice is attributable and auditable rather than silently authoritative.
- The agent's escalation chain treats medication/safety topics as hard routes to the veterinary source plus an explicit "confirm with your veterinarian" message; it never auto-resolves a conflict or auto-adjusts a medication schedule.
- The specialization rewrite is fact-preserving by construction (tone-only constraints) and the harness enforces a measured baseline divergence (token-Jaccard < 0.85) so the specialization cannot silently become a different answer.

## 3. What surprised me while testing reliability

- **String sorting would have broken the schedule.** Writing `test_sort_by_time_chronological_order` showed that sorting `"9:00"` as a string puts it after `"12:00"`. Sorting numerically on parsed (hour, minute) — and treating `"8:30"` ≡ `"08:30"` — was only locked in because the test forced it.
- **Roll-forward was the easiest place for a duplicate bug.** I expected id chaining (`task-001@2026-11-19`) to be fiddly, but the surprise was how many separate guarantees hide in "complete a task": no duplicates on double-completion, no roll for non-daily tasks, no roll on *un*-marking. Each became its own test because each failed differently in early versions.
- **Adjacent time slots are not conflicts.** My first mental model said two tasks touching at 08:30 overlap; the half-open interval check (end = start boundary → no conflict) proved otherwise, and `test_overlapping_adjacent_slots_do_not_conflict` pins it.
- **The never-raises design made failures boring.** Feeding bad dates and missing owners into `conflict_warnings()` produced empty lists, not tracebacks — which is the right behavior, but it also means bad input can pass unnoticed, which motivated documenting exact expected outputs in the human-evaluation table in `reflection.md`.

**Reliability evidence:** 20/20 automated tests pass (`pytest -q`, 0.01s), 6/6 documented human-review checks on a real `main.py` run (see `reflection.md` §4a), and 13/13 AI-layer evaluation checks pass (`python3 -m ai_enhancements.run_evals`) covering retrieval grounding, agent escalation decisions, and measured baseline/specialized divergence.

## 4. Collaboration with AI

Throughout the project I used AI for design brainstorming, debugging test failures, and refactoring suggestions in `pawpal_system.py`.

**One suggestion I accepted:** restructuring the owner/pet/task stores into id-keyed dictionaries (`_tasks_by_id`, `_tasks_by_pet_id`, plan keys of `date:pet_id`) instead of scanning flat lists. I accepted it because it directly fixed a real design weakness I'd recorded in my reflection (logic bottleneck on the list lookups), it made `load_task`/`load_pet` O(1), and it didn't make the code harder to read — the indexes sit behind small accessor methods, so call sites got simpler, not more complex. The test suite passed unchanged after the refactor, which confirmed the behavior was preserved.

**One suggestion I did not accept as written:** an AI suggestion to "simplify" the scheduling algorithms by collapsing conflict detection into the sort pass and resolving overlaps automatically (dropping or deferring the later task) during plan building. I rejected the auto-resolution half and kept detection separate:

- It was **out of scope and a poor fit**: PawPal's goal is a transparent daily checklist for a single owner, and silently hiding a medication task because a feeding overlapped it would be worse than showing the conflict. I recorded this as my scheduler's deliberate tradeoff in `reflection.md` §2b.
- It merged two responsibilities into one function, making the conflict logic harder to test in isolation — my tests (`test_overlapping_*`, `test_find_conflicts_*`) all target the standalone detector.

I verified the rejection by re-running `pytest -q` (still 20/20) and confirming via `main.py` that conflicts are still reported rather than resolved.
