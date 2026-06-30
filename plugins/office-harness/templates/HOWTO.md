# How to use this harness — <task name>

이 폴더는 "<task name>"을(를) 에이전트에게 맡기는 **하니스**입니다. 완료는 모델의
"다 됐어요"가 아니라 **두 게이트**로만 판정됩니다: 형식·사실을 보는 **검증자(verifier)**,
품질을 보는 **평가자(evaluator)**.

This folder is a harness for "<task name>". "Done" is decided by two gates — a
deterministic **verifier** and a separated **evaluator** — never by the model's say-so.

## 매 주기마다 이렇게 (3단계) / Each cycle, 3 steps

1. **소스를 새로고침합니다.** Claude Code에 **`/harness-pull`** 이라고 하면 라이브
   시스템(Notion·Gmail·Google Sheets·Slack 등)에서 이번 주기 데이터를 떠 `data/` 에
   읽기전용 스냅샷으로 동결합니다 — 처음 한 번만 소스·쿼리를 묻고, 그다음부터는 이 한
   명령이면 됩니다. (커넥터가 없거나 직접 넣는 게 편하면, export 파일을 `<source path>`
   에 그대로 넣어도 됩니다.)
2. Claude Code에 아래를 **그대로 붙여넣으세요**:

   > GOAL.md 계약대로 `<source path>` 에서 `<output path>` 를 써줘.
   > verify가 통과(exit 0)할 때까지 검증자가 지적한 항목만 고쳐 다시 돌려줘.
   > 통과하면 EVAL.md 루브릭으로, 작성자가 아닌 **다른 판정자**가 채점하게 해줘.
   > 매 단계 산출물은 핵심 요약을 응답(터미널/화면)에 바로 보여주고 파일로도 보내 검토하게 해주고, 애매하면 나에게 먼저 물어봐.

3. 결과를 검토합니다. **초록(CONVERGED)** 이면 당신이 게시/제출하면 끝.
   초록이 아니면(노랑·빨강·보라) 무엇을 사람이 처리해야 하는지 알려줍니다.

## 게이트 색이 무슨 뜻인가 (중요) / What the verdict colors mean

- **🟢 CONVERGED** = "형식 깨끗 + 출처에 충실 + 검토 준비됨." *"좋은 결과물"이라는 보증은 아닙니다* — 품질의 최종 판단은 당신 몫.
- **🟡 CAPPED** = 예산(루프/시간) 소진. 아직 완료 아님.
- **🔴 ESCALATE (exit 2)** = 에이전트가 못 고침(소스 누락·정의 변경 등) → 사람이 봐야 함.
- **🟣 AWAITING_HUMAN** = 발송·게시 같은 비가역 행동 전 당신 서명 대기. 하니스는 자동 게시하지 않습니다.

## 이 폴더 안에 / What's in here

| 파일 | 뜻 |
|---|---|
| `GOAL.md` | 계약 — 무엇을 / 무엇에서 / 어떤 기준으로 |
| `harness.config.json` | 검증자 설정 — **읽을 수 있는 규칙(코드 아님)** |
| `EVAL.md` | 품질 루브릭 (다른 판정자가 채점) |
| `CLAUDE.md` | 반복 룰 (학습된 룰이 여기로 승격) |
| `data/` | 출처 — 에이전트는 절대 수정 안 함 |
| `runs/` | 산출물 + 런 기록(JSON) |
| `dashboard.html` | 관제 화면 — `/harness-dashboard`로 갱신 |

## 직접 돌리고 싶을 때 / Run it yourself

```bash
python3 -m harness_verify <output path> --config harness.config.json   # exit 0 통과 / 1 수정가능 / 2 사람 필요
```

막히면 Claude Code에 **"이 하니스 다시 돌려줘"** 라고만 해도 됩니다. 어렵게 생각하지 마세요.
