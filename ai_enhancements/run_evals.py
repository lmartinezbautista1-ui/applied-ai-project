#!/usr/bin/env python3
"""PawPal+ evaluation harness.

Runs the whole enhanced system (RAG, agent, specialization, domain scheduler)
against a predefined set of inputs and prints a pass/fail summary with
scores and confidence. Exit code 0 iff every check passes.

Usage:  python3 -m ai_enhancements.run_evals
"""

from datetime import date, timedelta
from typing import List, Optional

from pawpal_system import App, CareTask, Owner, Pet
from .knowledge_base import Retriever
from .rag import generate_grounded_answer
from .agent import PawPalAgent
from .specialization import apply_owner_tone, token_jaccard


# ---------------------------------------------------------------------- #
# Fixture: a small PawPal world used by all checks
# ---------------------------------------------------------------------- #
def build_app() -> App:
    app = App()
    owner = Owner("owner-001", "Eval Owner", "eval@example.com")
    app.save_owner(owner)
    buddy = Pet("pet-001", owner.owner_id, "Buddy", "Dog", "Golden Retriever", 4)
    luna = Pet("pet-002", owner.owner_id, "Luna", "Cat", "Siamese", 2)
    app.save_pet(buddy)
    app.save_pet(luna)
    app.save_task(CareTask("t-001", buddy.pet_id, "Morning feeding", "daily",
                           10, "high", "08:00"))
    app.save_task(CareTask("t-002", buddy.pet_id, "Brush fur", "daily",
                           15, "low", "08:00"))
    app.save_task(CareTask("t-003", luna.pet_id, "Give medication", "daily",
                           5, "high", "09:00"))
    app.save_task(CareTask("t-004", luna.pet_id, "Vet appointment", "weekly",
                           30, "high", "12:00", ))
    # attach weekday for weekly task
    app.load_task("t-004").weekday = date.today().strftime("%A").lower()
    return app


# ---------------------------------------------------------------------- #
# Check helpers
# ---------------------------------------------------------------------- #
class Check:
    def __init__(self, name: str, passed: bool, detail: str, score: Optional[float] = None):
        self.name, self.passed, self.detail, self.score = name, passed, detail, score


def run_checks() -> List[Check]:
    checks: List[Check] = []

    def add(name, passed, detail, score=None):
        checks.append(Check(name, bool(passed), detail, score))

    # --- RAG checks ------------------------------------------------------
    retriever = Retriever()

    r = generate_grounded_answer("how often should I feed my adult dog?",
                                 retriever, source_contains="internal")
    add("rag: feeding query retrieves feeding doc",
        "feeding" in r["answer"].lower() and r["sources"],
        f"retrieved={r['retrieved_count']}, top={r['sources'][0]['id'] if r['sources'] else 'none'}",
        score=r["sources"][0]["score"] if r["sources"] else 0.0)

    r_golden = generate_grounded_answer("golden retriever exercise and brushing",
                                        retriever)
    add("rag: breed query ranks breed doc first",
        r_golden["sources"] and r_golden["sources"][0]["id"] == "kb-dog-001",
        f"top={r_golden['sources'][0]['id'] if r_golden['sources'] else 'none'}",
        score=r_golden["sources"][0]["score"] if r_golden["sources"] else 0.0)

    r_fallback = generate_grounded_answer("stock market quarterly dividend report", retriever)
    add("rag: out-of-domain query falls back without guessing",
        r_fallback["fallback"] and "won't guess" in r_fallback["answer"],
        "fallback path triggered correctly")

    r_vet = generate_grounded_answer("missed medication dose", retriever,
                                     source_contains="veterinary")
    add("rag: vet-source filter returns only veterinary docs",
        all("veterinary" in s["source"].lower() for s in r_vet["sources"]) and r_vet["sources"],
        f"sources={[s['id'] for s in r_vet['sources']]}")

    # --- Agent checks ----------------------------------------------------
    app = build_app()
    agent = PawPalAgent(app, retriever, trace_path="agent_traces.md")
    today = date.today().isoformat()

    result = agent.run("Is my pet's medication schedule okay?", "owner-001", today)
    add("agent: multi-step trace has PLAN/ACT/DECIDE/ANSWER",
        {e["kind"] for e in result["trace"]} >= {"PLAN", "TOOL", "DECIDE", "ANSWER"},
        f"{len(result['trace'])} steps, decision={result['decision']}")

    add("agent: safety question triggers vet escalation",
        result["decision"] == "ESCALATE",
        "medication query routed through veterinary source")

    result2 = PawPalAgent(app, retriever, trace_path="agent_traces.md").run(
        "when should I brush my dog?", "owner-001", today)
    add("agent: routine question answered directly",
        result2["decision"] == "ANSWER_DIRECTLY",
        "non-safety query stays in the normal path")

    add("agent: trace persisted to agent_traces.md",
        __import__("os").path.exists("agent_traces.md"),
        "trace file written by save_trace()")

    # --- Specialization checks -------------------------------------------
    base = generate_grounded_answer("missed medication dose", retriever)
    spec = apply_owner_tone(base)
    sim = token_jaccard(base["answer"], spec["answer"])
    add("specialization: output measurably differs from baseline",
        sim < 0.85 and spec["answer"] != base["answer"],
        f"token-Jaccard={sim:.2f} (lower = more rewritten)",
        score=sim)

    spec_text = spec["answer"].lower()
    add("specialization: jargon removed / 'vet' used",
        "veterinarian" not in spec_text and "vet" in spec_text,
        "constrained vocabulary applied")
    add("specialization: third-person 'owner' phrasing removed",
        "the owner" not in spec_text and "an owner" not in spec_text,
        "owner-tone pronoun rule holds")

    # --- Domain regression checks ----------------------------------------
    plan_tasks = app.build_owner_plan(today, "owner-001")
    add("domain: plan sorted by time with priority tiebreak",
        [t.description for t in plan_tasks[:2]] == ["Morning feeding", "Brush fur"],
        f"first two={[t.description for t in plan_tasks[:2]]}")

    tomorrow = (date.today() + timedelta(days=1)).isoformat()
    add("domain: weekly vet task not due tomorrow",
        all("Vet appointment" not in t.description for t in app.build_owner_plan(tomorrow, "owner-001")),
        "weekday gating works")

    return checks


def main() -> None:
    checks = run_checks()
    width = 70
    print("=" * width)
    print("PawPal+ Evaluation Harness — predefined input suite")
    print("=" * width)
    passed = 0
    for c in checks:
        status = "PASS" if c.passed else "FAIL"
        score = f" | score={c.score:.2f}" if c.score is not None else ""
        print(f"[{status}] {c.name}{score}")
        print(f"        {c.detail}")
        passed += int(c.passed)
    print("-" * width)
    print(f"{passed}/{len(checks)} checks passed  "
          f"(confidence: {'HIGH' if passed == len(checks) else 'REVIEW NEEDED'})")
    print("=" * width)
    raise SystemExit(0 if passed == len(checks) else 1)


if __name__ == "__main__":
    main()
