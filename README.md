# PawPal+ — Module 2 Project

**PawPal+** (originally built in Modules 1–3) is a Python + Streamlit pet-care planning assistant. Its original goal was to help a busy pet owner stay consistent with care tasks — walks, feedings, medication, grooming — by letting them register pets, schedule tasks with durations and priorities, and generate a sorted daily plan that explains itself. From the start it also flagged scheduling conflicts, tracked completion, and handled recurring (daily/weekly) tasks automatically.

## Title and Summary

PawPal+ turns scattered pet-care to-dos into a conflict-checked, priority-sorted daily schedule across **multiple pets**, with reasoning you can see. It matters because pet owners juggle time-sensitive, safety-critical tasks (medication, vet visits) alongside routine ones — and a schedule that silently double-books you, or drops a high-priority med time, fails quietly. PawPal+ makes those failures loud instead of silent.

## Architecture Overview

PawPal+ follows a plan–check–explain pipeline, mirrored in the Mermaid source at [`diagrams/system_diagram.md`](diagrams/system_diagram.md):

```
Owner input ──▶ Input validation ──▶ Care information retriever
                                            │
                                            ▼
                            AI planner: source-grounded daily schedule
                                            │
                                            ▼
              Reliability evaluator (time fit · priority coverage ·
                       source support · safety)
                        │            │             │
                      Pass     Needs correction  Still fails
                        │            │             │
                        ▼            ▼             ▼
              Show plan +        Revise once      Hand back to
              explanation to     with evaluator   owner to clarify /
              owner              feedback         consult a vet
```

- **Owner input** — pet profiles and care tasks (frequency, duration, priority, preferred time) come from the Streamlit UI (`app.py`) or the terminal demo (`main.py`); both sit on the same domain layer.
- **Planner** — `App.build_plan(date, pet_id)` in `pawpal_system.py` selects the tasks actually due that day (`daily`, `weekly` by weekday match, or `once`), sorts them by time with a priority tiebreaker, and stores the result in a `DailyPlan`.
- **Reliability evaluator** — overlap detection (`DailyPlan.overlapping()`, half-open minute intervals, plus cross-pet checks via `App.find_conflicts`) plays the evaluator role: plans either pass, get warnings surfaced to the owner, or get handed back for the owner to clarify.
- **Logging / explanation** — every plan is rendered with priority icons, conflict warnings, and a completion progress bar, so the *why* is visible next to the *what*.

## AI Enhancements (RAG, Agentic Workflow, Specialization, Evaluation)

PawPal+ was extended with a dependency-free AI layer in [`ai_enhancements/`](ai_enhancements/) — no API key required, every component is deterministic and tested.

### 1. RAG over custom, multi-source documents

`ai_enhancements/knowledge_base.py` holds 7 curated care documents from **3 distinct sources** (an internal care handbook, veterinary safety notes, and breed guides), and `ai_enhancements/rag.py` generates answers grounded in retrieved chunks with explicit citations. Retrieval supports a **source filter** — medication/safety questions are restricted to the veterinary source only. When nothing relevant is retrieved, the system says so instead of guessing.

**Before → After example** (query: *"How often should I feed my adult dog?"*):

| | Before (no RAG) | After (RAG) |
|-|-----------------|-------------|
| **Answer** | Nothing to draw on — either a hardcoded FAQ or, with a generative model, an untraceable free-form answer | "Based on 'Daily feeding routine for dogs and cats': Feed adult dogs twice a day, morning and evening, at consistent times. Adult cats prefer smaller, more frequent meals…" — with cited source `kb-general-001` (score 19.50) |
| **Traceability** | None | Every sentence maps to a retrieved document id + source label |
| **Out-of-scope queries** | Silent guess or crash | Explicit fallback: "I don't have a source document covering that question, so I won't guess…" |

### 2. Agentic workflow: multi-step reasoning with tool calls

`ai_enhancements/agent.py` implements a `PawPalAgent` that answers care questions through an explicit **PLAN → ACT → DECIDE → ANSWER** chain, calling real tools against the PawPal domain and the RAG layer:

- **Tools:** `list_pets()`, `get_daily_plan(date)`, `check_conflicts(date)`, `retrieve_knowledge(query, source_filter)`
- **Decision chain:** a DECIDE step routes safety-relevant questions (medication, toxicity, lethargy) through the veterinary source and escalates to vet guidance; ordinary conflicts stay as surface warnings; missing knowledge blocks guessing.
- **Reasoning traces:** every thought, tool call, observation, decision and answer is logged and appended to **`agent_traces.md`** — a committed log of intermediate reasoning. Example from a real run (see that file for full traces):

```
- Step 3 — 🔧 Tool: get_daily_plan('2026-11-26'), check_conflicts('2026-11-26')
- Step 3 — 👁 Observe: Plan has 4 tasks; conflict warnings: 1
- Step 4 — 🔧 Tool: retrieve_knowledge('Is my pet's medication schedule okay?', source_contains=veterinary)
- Step 5 — ⚖️ Decide: ESCALATE: medication/safety question → veterinary source required
- Step 6 — ✅ Answer: Composed final answer from 4 evidence pieces.
```

### 3. Specialization: few-shot "owner tone" with a measured baseline gap

`ai_enhancements/specialization.py` constrains output into a PawPal **owner tone** defined by 3 few-shot pattern examples (missed dose, double-booked slot, busy day): imperative lead, ≤ 25-word sentences, jargon-free ("vet" not "veterinarian"), third-person "owner" phrasing eliminated, and a closing next step. The rewrite is deterministic, quoted source titles are protected, and it can only constrain *tone* — never change facts.

**Measured difference vs. baseline** (token-Jaccard, computed by the harness):

> Baseline: "…This is general care guidance, not veterinary advice; contact a veterinarian for medical concerns." → Specialized: "…Contact a vet for medical concerns." — **Jaccard = 0.80**, with a harness check enforcing < 0.85 so the divergence is pinned, not anecdotal.

### 4. Evaluation harness

```bash
python3 -m ai_enhancements.run_evals
```

Runs 13 predefined checks (4 RAG retrieval/grounding, 4 agent reasoning/escalation, 3 specialization, 2 domain regression) against a fixture world and prints a scored pass/fail summary with a confidence rating:

```
13/13 checks passed  (confidence: HIGH)
```

Each check prints its measured score (retrieval similarity, Jaccard divergence, step count), and the script exits non-zero if any check fails — CI-friendly.

## Setup Instructions

```bash
# 1. Clone / enter the project
cd applied-ai-system-final

# 2. Create and activate a virtual environment
python3 -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate

# 3. Install dependencies
pip install -r requirements.txt

# 4. Run the Streamlit app (web UI)
streamlit run app.py

# — or — run the terminal demo
python3 main.py

# — or — run the test suite
python3 -m pytest -q
```

## Sample Interactions

All three outputs below were produced by running `python3 main.py` on the current code (2026-11-28) — they are real, not mocked.

**Interaction 1 — mixed-pet day plan, sorted with priority tiebreaker:**

```
Today's Schedule - 2026-11-28 | Owner: Luis Martinez
=============================================
08:00 - Buddy: Morning feeding (10 minutes, high priority)
08:00 - Buddy: Brush fur (15 minutes, low priority)
09:00 - Luna: Give medication (5 minutes, high priority)
12:00 - Luna: Vet appointment (30 minutes, high priority)
12:00 - Buddy: Midday feeding (20 minutes, medium priority)
15:30 - Luna: Afternoon walk (30 minutes, medium priority)
18:00 - Buddy: Evening feeding (10 minutes, medium priority)
--:-- - Luna: Trim nails (20 minutes, low priority)
```

*What this shows:* the demo feeds tasks in deliberately scrambled order; the planner sorts them by (hour, minute), breaks the 08:00 tie high-priority-first (`Morning feeding` before `Brush fur`), and pushes the untimed task to last as `--:--`.

**Interaction 2 — conflict detection (including across different pets):**

```
WARNING: 2 scheduling conflict(s) detected!
  - 08:00: 'Morning feeding' (Buddy) overlaps with 'Brush fur' (Buddy)
  - 12:00: 'Midday feeding' (Buddy) overlaps with 'Vet appointment' (Luna)
```

*What this shows:* the evaluator compares half-open time intervals and catches a cross-pet collision — Buddy's midday feeding and Luna's vet appointment can't both happen at 12:00 even though they belong to different pets.

**Interaction 3 — filtering by pet and completion status:**

```
Filter: tasks for Luna
=============================================
09:00 - Luna: Give medication (5 minutes, high priority)
12:00 - Luna: Vet appointment (30 minutes, high priority)
15:30 - Luna: Afternoon walk (30 minutes, medium priority)
--:-- - Luna: Trim nails (20 minutes, low priority)

Filter: completed tasks
=============================================
08:00 - Buddy: Morning feeding (10 minutes, high priority)

Filter: Buddy + incomplete
=============================================
08:00 - Buddy: Brush fur (15 minutes, low priority)
12:00 - Buddy: Midday feeding (20 minutes, medium priority)
18:00 - Buddy: Evening feeding (10 minutes, medium priority)
```

*What this shows:* `App.filter_tasks(pet_name, completed)` combines pet and status filters, case-insensitively, and re-sorts the results. Because `Morning feeding` was marked complete, it appears only under "completed" and disappears from the incomplete views. In the Streamlit UI, marking a daily task complete also auto-generates tomorrow's occurrence (id like `task-001@2026-11-29`) with duplicate suppression.

## Design Decisions

- **One shared domain layer, two front-ends.** All logic lives in `pawpal_system.py`; `app.py` (Streamlit) and `main.py` (terminal) are thin wrappers. *Trade-off:* slightly more upfront structure than putting logic in the UI, but it made testing trivial — 20 tests run in ~0.03s with no UI involved.
- **Indexed dictionaries over scans.** `App` keeps `_owners_by_id`, `_pets_by_id`, `_tasks_by_id`, `_tasks_by_pet_id`, `_plans_by_key` for O(1) lookups, with cascading deletes. *Trade-off:* more bookkeeping on every save/delete, but deletes stay correct (deleting a pet removes its tasks and plans) without full-collection sweeps.
- **Half-open intervals for overlap.** A task occupies `[start, start + duration)`, so a task ending at 08:10 and one starting at 08:10 do **not** conflict — matching how people actually think about back-to-back appointments. The sorted-start scan also breaks early once overlap is impossible.
- **Deterministic scheduling instead of free-form AI generation.** The plan comes from explicit rules (due-date filtering, sorting, conflict checks), so identical input always yields an identical, explainable schedule. *Trade-off:* less flexibility than a generative planner, but no hallucinated tasks and every ordering decision can be traced to a rule.
- **Warnings, not silent fixes.** Conflicts are surfaced to the owner (terminal warnings, `st.warning` in the UI) rather than auto-resolved. *Trade-off:* the owner does one more click, but they keep final say over which task to move.

- **Testing Summary** header stays at the bottom; see also the new AI-enhancement harness (`python3 -m ai_enhancements.run_evals`, 13/13 pass).

## Testing Summary

- **What worked:** 20 tests pass (`tests/test_pawpal.py` + `tests/test_model_relationships.py`) covering schedule sorting, daily/weekly due dates, recurring-task creation without duplicates, completion tracking, and conflict detection within and across pets. Edge cases held up: adjacent tasks correctly do not conflict, untimed tasks are ignored by overlap checks, and repeated completions don't spawn duplicate recurring tasks. Additionally, `python3 -m ai_enhancements.run_evals` runs 13 AI-layer checks (RAG retrieval, agent reasoning, specialization divergence, domain regression) — 13/13 pass.
- **What didn't (at first):** early overlap logic treated 08:10–08:20 and 08:20–08:30 as conflicting until I switched to half-open intervals; recurring-task ids originally duplicated until base ids were recovered by stripping any existing `@date` suffix before cloning.
- **What I learned:** writing the conflict and recurrence tests *first* exposed the design mistakes before they reached the UI — half-open intervals and id-suffix recovery were both invented to make a failing test pass.

## Reflection

Building PawPal+ taught me that the hardest part of an "AI-style" assistant isn't generating a plan — it's **checking** one. Sorting a list is easy; deciding that two intervals overlap, that an 08:10 start isn't a conflict with an 08:10 end, and that a recurring clone shouldn't duplicate — that's where correctness lives. I also learned to prefer rules I can test over intelligence I can't: every behavior in this app is deterministic and covered by a test, which made debugging feel like reading rather than guessing. If I extended this toward generative AI (e.g., an LLM suggesting enrichment activities), I'd keep the same shape — generate, then pass through a reliability evaluator before anything reaches the owner — because this project showed me that evaluation is what makes automation trustworthy.

---

*My graded responsible-AI reflection — how I collaborated with AI, suggestions I accepted or rejected, and my system's limitations — is in [`model_card.md`](model_card.md).*

