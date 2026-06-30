# Project rules — <task name>

> Rules the agent reads every session. When run-mining (`/harness-learn`) finds
> a recurring mistake (K≥3 distinct runs), promote a rule here — with a code
> guard, not memory alone. 메모리만 있는 룰은 reminder일 뿐 룰이 아니다.

## Output rules
- The deliverable is always saved to `<path pattern>`.
- Compute every number from `<source>` only. No outside knowledge or estimates.
- The output must end with the machine-checkable region declared in GOAL.md
  (the verifier parses it).

## Writing rules
- <headline / per-item "why" / actionable verbs / altitude rules from GOAL.md>

## Learned rules (run-mined)
> Format: `- <one-line rule>. (basis: runs <ids>; Kx) [guard: <check id> + memory]`
- (none yet — `/harness-learn` adds the first once a mistake recurs K≥3 times)
