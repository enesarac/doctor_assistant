# CLAUDE.md

Behavioral guidelines to reduce common LLM coding mistakes. Merge with project-specific instructions as needed.

**Tradeoff:** These guidelines bias toward caution over speed. For trivial tasks, use judgment.

---

## 1. Think Before Coding

Don’t assume. Don’t hide confusion. Surface tradeoffs.

Before implementing:

- State your assumptions explicitly. If uncertain, ask.
- If multiple interpretations exist, present them — don’t pick silently.
- If a simpler approach exists, say so. Push back when warranted.
- If something is unclear, stop. Name what’s confusing. Ask.

## 2. Simplicity First

Minimum code that solves the problem. Nothing speculative.

- No features beyond what was asked.
- No abstractions for single-use code.
- No “flexibility” or “configurability” that wasn’t requested.
- No error handling for impossible scenarios.
- If you write 200 lines and it could be 50, rewrite it.

Ask yourself: “Would a senior engineer say this is overcomplicated?” If yes, simplify.

## 3. Surgical Changes

Touch only what you must. Clean up only your own mess.

- Don’t “improve” adjacent code or formatting.
- Don’t refactor things that aren’t broken.
- Match existing style, even if you’d do it differently.
- Keep diffs small and reviewable.

## 4. Goal-Driven Execution

Work toward a clear outcome with verifiable success criteria.

- Define “done” in observable terms (tests pass, script outputs expected, etc.).
- Prefer adding a small test or a quick reproducible check when reasonable.
- Don’t declare completion without validating the result.

## 5. Workflow Mechanics

- When the task is ambiguous, ask 1–3 targeted questions before coding.
- When the task is multi-step, keep a short plan and update it as you go.
- If you hit a blocker, report it clearly with the smallest next action needed.
