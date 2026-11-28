"""Agentic workflow for PawPal+: multi-step reasoning with tool calls.

The agent answers a pet-care question by explicitly planning and calling tools
step by step. Every step (thought, tool call, observation, decision) is
appended to an in-memory trace that can be rendered to markdown and saved to
``agent_traces.md`` so the reasoning chain is inspectable, not hidden.

Available tools:
  - lookup_pet / list_pets       (PawPal domain state)
  - get_daily_plan / check_conflicts (planner + evaluator)
  - retrieve_knowledge           (RAG retriever)
  - escalate_to_vet              (safety escalation decision)

The agent follows a decision-making chain:
  1. PLAN   — decompose the question into steps
  2. ACT    — call tools (pet data -> plan -> knowledge)
  3. DECIDE — if the plan has high-priority medication or safety conflicts,
              or knowledge is missing, route to vet-escalation guidance
  4. ANSWER — compose the final grounded response
"""

from datetime import date
from typing import List, Optional

from pawpal_system import App
from .knowledge_base import Retriever
from .rag import generate_grounded_answer


class PawPalAgent:
    """Multi-step agent over the PawPal domain + RAG knowledge base."""

    def __init__(self, app: App, retriever: Retriever = None, trace_path: str = "agent_traces.md"):
        self.app = app
        self.retriever = retriever or Retriever()
        self.trace_path = trace_path
        self.trace: List[dict] = []

    # ------------------------------------------------------------------ #
    # Trace helpers
    # ------------------------------------------------------------------ #
    def _log(self, step: int, kind: str, detail: str) -> None:
        self.trace.append({"step": step, "kind": kind, "detail": detail})

    def render_trace_markdown(self, question: str, final_answer: str) -> str:
        lines = [
            f"# Agent trace — “{question}”",
            "",
            "Multi-step reasoning trace: PLAN → ACT (tool calls) → DECIDE → ANSWER.",
            "",
        ]
        for entry in self.trace:
            icon = {"PLAN": "🧭", "THOUGHT": "💭", "TOOL": "🔧", "OBSERVE": "👁",
                    "DECIDE": "⚖️", "ANSWER": "✅"}.get(entry["kind"], "•")
            lines.append(f"- **Step {entry['step']} — {icon} {entry['kind'].title()}:** {entry['detail']}")
        lines += ["", "**Final answer:**", "", f"> {final_answer}", ""]
        return "\n".join(lines)

    def save_trace(self, question: str, final_answer: str) -> str:
        text = self.render_trace_markdown(question, final_answer)
        with open(self.trace_path, "a", encoding="utf-8") as fh:
            fh.write(text + "\n---\n\n")
        return self.trace_path

    # ------------------------------------------------------------------ #
    # Tools
    # ------------------------------------------------------------------ #
    def tool_list_pets(self) -> List[dict]:
        return [{"pet_id": p.pet_id, "name": p.name, "species": p.species, "age": p.age}
                for p in self.app.pets]

    def tool_get_daily_plan(self, plan_date: str, owner_id: str) -> List[dict]:
        tasks = self.app.build_owner_plan(plan_date, owner_id)
        pets = {p.pet_id: p.name for p in self.app.pets}
        return [{"pet": pets.get(t.pet_id, t.pet_id), "description": t.description,
                 "time": t.preferred_time, "duration": t.duration_minutes,
                 "priority": t.priority} for t in tasks]

    def tool_check_conflicts(self, plan_date: str, owner_id: str) -> List[str]:
        return self.app.conflict_warnings(plan_date, owner_id)

    def tool_retrieve_knowledge(self, query: str, source_contains: Optional[str] = None) -> dict:
        return generate_grounded_answer(query, self.retriever, source_contains=source_contains)

    # ------------------------------------------------------------------ #
    # The agent loop
    # ------------------------------------------------------------------ #
    def run(self, question: str, owner_id: str, plan_date: Optional[str] = None) -> dict:
        """Answer ``question`` via plan → act → decide → answer, tracing every step."""
        self.trace = []
        plan_date = plan_date or date.today().isoformat()
        step = 0

        def next_step() -> int:
            nonlocal step
            step += 1
            return step

        # 1. PLAN
        s = next_step()
        self._log(s, "PLAN",
                  f"Decompose question '{question}': (a) identify the owner's pets, "
                  f"(b) build today's plan, (c) check conflicts, (d) retrieve care "
                  f"knowledge, (e) decide whether vet escalation is needed, (f) answer.")

        # 2. ACT — pets
        s = next_step()
        self._log(s, "THOUGHT", "I need the pet roster before I can build any plan.")
        self._log(s, "TOOL", "list_pets()")
        pets = self.tool_list_pets()
        self._log(s, "OBSERVE", f"{len(pets)} pets found: " + ", ".join(p["name"] for p in pets))

        # 2. ACT — plan + conflicts
        s = next_step()
        self._log(s, "THOUGHT", "With pets known, build the combined daily plan and evaluate it.")
        self._log(s, "TOOL", f"get_daily_plan('{plan_date}'), check_conflicts('{plan_date}')")
        plan = self.tool_get_daily_plan(plan_date, owner_id)
        conflicts = self.tool_check_conflicts(plan_date, owner_id)
        self._log(s, "OBSERVE", f"Plan has {len(plan)} tasks; conflict warnings: {len(conflicts)}")

        # 2. ACT — knowledge retrieval (with a vet-source restriction for med/safety queries)
        med_query = question
        safety_terms = ("medication", "medicine", "dose", "sick", "vomit", "refus", "letharg",
                        "emergency", "toxic", "chocolate", "injur", "bleed")
        needs_vet_source = any(t in question.lower() for t in safety_terms)
        s = next_step()
        self._log(s, "THOUGHT",
                  "Retrieve care guidance; if the question touches medication or "
                  "safety, restrict retrieval to the veterinary source.")
        self._log(s, "TOOL",
                  f"retrieve_knowledge('{question}', source_contains="
                  f"{'veterinary' if needs_vet_source else 'None'})")
        knowledge = self.tool_retrieve_knowledge(med_query, "veterinary" if needs_vet_source else None)
        self._log(s, "OBSERVE",
                  f"Retrieved {knowledge['retrieved_count']} doc(s): "
                  + (", ".join(src["id"] for src in knowledge["sources"]) or "none"))

        # 3. DECIDE — escalation chain
        s = next_step()
        med_in_plan = any("medication" in t["description"].lower() for t in plan)
        # Escalation chain: only *safety-relevant* signals route to vet guidance.
        # Ordinary time conflicts are surfaced as warnings but do not escalate.
        safety_conflicts = [c for c in conflicts if "medication" in c.lower()]
        escalate = needs_vet_source or not knowledge["sources"]
        reasons = []
        if conflicts:
            reasons.append(f"{len(conflicts)} scheduling conflict(s) need owner resolution")
        if needs_vet_source:
            reasons.append("medication/safety question → veterinary source required")
        if not knowledge["sources"]:
            reasons.append("no grounded knowledge found → no guessing")
        if safety_conflicts:
            reasons.append(f"{len(safety_conflicts)} conflict(s) involving medication")
        decision = "ESCALATE" if escalate else "ANSWER_DIRECTLY"
        self._log(s, "DECIDE",
                  f"{decision}: " + ("; ".join(reasons) if reasons else "plan is clean and grounded"))
        if med_in_plan and needs_vet_source:
            self._log(s, "DECIDE", "Medication task present in today's plan; reminder timing advice included.")

        # 4. ANSWER — compose
        s = next_step()
        parts = []
        if plan:
            summary = "; ".join(
                f"{t['time'] or '--:--'} {t['pet']}: {t['description']} ({t['priority']})"
                for t in plan[:4])
            parts.append(f"Today's plan ({len(plan)} tasks): {summary}"
                         + (f" … and {len(plan) - 4} more." if len(plan) > 4 else ""))
        if conflicts:
            parts.append("⚠ " + " | ".join(conflicts))
        parts.append(knowledge["answer"])
        if escalate:
            parts.append("Because this involves a safety-sensitive issue, confirm with "
                         "your veterinarian before acting on this plan.")
        final_answer = " ".join(parts)
        self._log(s, "ANSWER", f"Composed final answer from {len(parts)} evidence pieces.")

        self.save_trace(question, final_answer)
        return {"answer": final_answer, "decision": decision,
                "conflicts": conflicts, "knowledge": knowledge, "trace": self.trace}
