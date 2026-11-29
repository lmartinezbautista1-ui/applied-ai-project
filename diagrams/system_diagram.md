# PawPal+ System Diagram

This diagram shows how PawPal+ uses a pet profile, care tasks, and relevant care guidance to create and check a daily plan. The reliability evaluator affects the result: it can approve a plan, request one revision, or route an unresolved issue to the owner for review.

```mermaid
flowchart TD
    U[Owner enters pet profile, tasks, priorities, and available time] --> V[Input validation]
    V --> R[Care information retriever]
    R --> A[AI planner creates a source-grounded daily schedule]
    A --> E[Reliability evaluator checks time fit, priority coverage, source support, and safety]
    E -->|Pass| O[Show schedule and explanation to owner]
    E -->|Needs correction| C[Revise plan once using evaluator feedback]
    C --> E
    E -->|Still fails| H[Show issue and ask owner to clarify or review]
    H -->|Updated details| V
    H -->|Health concern| D[Direct owner to consult a veterinarian]
    O --> F[Owner reviews, edits, or accepts plan]
    T[Fixed test scenarios] --> A
    T --> E
    E --> L[Log checks, result, and errors]
    A --> L
```

The fixed test scenarios exercise the same planner and evaluator used by the app. The evaluator checks whether a proposed schedule meets the app's measurable constraints; the owner reviews the final plan and can correct missing or inaccurate details.

