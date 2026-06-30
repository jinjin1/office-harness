---
name: harness-ship
description: "Package a VERIFIED office-harness deliverable for sharing — a self-contained PDF/HTML plus a ready-to-send email DRAFT — but ONLY if the run is CONVERGED. It is the gated last mile: it re-runs the deterministic verifier against the exact bytes being shipped (catching a doc edited after sign-off), refuses anything that isn't done (AWAITING_HUMAN / CAPPED / ESCALATE block), stamps the shared file with a provenance cover (\"faithful to the snapshot, not true about the business\"), and writes a ship-manifest audit record. The email is a DRAFT — never auto-sent; the human presses send. Use after /harness-run produces a green deliverable you want to share. Triggers: \"/harness-ship\", \"ship this\", \"make a PDF of the report\", \"email this to stakeholders\", \"share the digest\", \"공유용으로 만들어줘\", \"PDF로 뽑아줘\", \"이거 보내게 준비해줘\"."
---

# /harness-ship — the gated last mile (verified → shareable)

`/harness-run` decides **done**; this skill decides **shareable**. They are not the
same gate. A deliverable can be CONVERGED *and still* get edited, go stale, or be the
wrong file by the time someone shares it — so ship **re-establishes both gates at ship
time** and packages a self-contained PDF/HTML + an email **draft**. **Only a CONVERGED,
still-passing, identity-matched deliverable leaves the building.**

`/harness-run`은 *완료*를 판정하고, 이 스킬은 *공유 가능*을 판정한다 — 다른 게이트다.
출고 직전 두 게이트를 **다시** 세워(사인오프 뒤 누가 고쳤는지까지 잡는다), 검증된
산출물만 공유용 PDF/HTML + 이메일 **초안**으로 포장한다. **전송은 사람이 누른다.**

## Operating principles (shared with the other build steps)
- **Match the user's language** — the email draft's body, the cover narrative, and your summary go in whatever language the user writes to you in (key terms glossed in English on first use), never a hardcoded default. The provenance cover's canonical tokens — the verdict strings (`CONVERGED`/…), `output_sha256`, `as_of`, file names, and config keys — stay English so the proof stays machine-checkable.
- **The gate is the product — never route around it.** Do NOT hand-make a PDF or paste
  the text into an email yourself to "just send it." If it isn't CONVERGED, ship blocks
  and you explain why + the one command to fix it. A bypassed gate is the one failure mode
  that destroys the whole point.
- **Draft, never send.** Sending is outward-facing and irreversible, so it is always the
  human's action. The engine writes a `.eml` *draft*; even with a mail connector, create a
  **draft**, never send. Confirm the recipient before doing anything outward-facing.
- **Surface what you packaged** — SendUserFile the PDF (and/or HTML) AND render a summary
  inline (verdict · gates re-checked · what's in the package · recipient). Don't just say
  "shipped it."
- **Ask, don't assume** — if the run, the recipient, or the format is ambiguous, use
  AskUserQuestion. Shipping the wrong week to the wrong list is hard to take back.
- **End with the next move** — the draft is ready; the user opens it and presses send (or
  asks you to file it as a Gmail draft).

## Steps

1. **Locate the triple.** Find the deliverable (`runs/<id>.md`), its run record
   (`runs/<id>.json`), and the `harness.config.json`. If which run to ship is unclear, ask
   — default to the latest **CONVERGED** run, never a newer non-green one.
2. **Run the gate** (this is the whole skill):
   ```bash
   python3 -m harness_control.ship runs/<id>.md \
       --run runs/<id>.json --config harness.config.json --now <YYYY-MM-DD> \
       --title "<doc/email title>" --to "<recipient>" --from "<sender>" --json
   ```
   - **exit 2 / 1 → BLOCKED.** Write nothing outward. Read `reasons[]` and route:
     - verdict `AWAITING_HUMAN` → *"이 산출물은 사인오프 대기 중 — `/harness-run`으로 사람 승인을 마치면 출고됩니다."*
     - verdict `CAPPED`/`ESCALATE` → it never converged; back to `/harness-run`.
     - re-verify **exit 1** (drifted) → the file changed since it passed; re-run `/harness-run`.
     - identity **MISMATCH** → this isn't the file that was verified; ship the verified one.
   - **exit 0 → SHIPPED.** The engine wrote, next to the deliverable, `ship/<id>.html`
     (print-ready, provenance cover), `ship/<id>.eml` (draft), and `ship/ship-manifest.json`.
3. **Render the PDF (best-effort, outside the engine).** PDF rendering needs a renderer, so
   it is deliberately not in the deterministic engine. Convert `ship/<id>.html → ship/<id>.pdf`
   with whatever is installed — try in order:
   ```bash
   "$(command -v chromium || echo /Applications/Google\ Chrome.app/Contents/MacOS/Google\ Chrome)" \
       --headless --disable-gpu --no-pdf-header-footer --print-to-pdf=ship/<id>.pdf "file://$PWD/ship/<id>.html"
   # or: wkhtmltopdf ship/<id>.html ship/<id>.pdf   |   weasyprint ship/<id>.html ship/<id>.pdf
   ```
   If none is available, the HTML is already print-ready — tell the user **Cmd-P → Save as
   PDF**. Then **re-run step 2 adding `--pdf ship/<id>.pdf`** so the draft and manifest embed it
   (ship is deterministic + idempotent — re-running just re-confirms the gate and attaches the PDF).
4. **Surface + hand off.** SendUserFile the PDF (and HTML if they want the source); render the
   inline summary (verdict, both gates re-checked, recipient, files). Then: *"이메일 초안
   `ship/<id>.eml` 준비됨 — 열어서 보내시면 됩니다. Gmail 초안으로 넣어드릴까요?"* If they say
   yes and a mail connector is available, create a **draft** (e.g. Gmail `create_draft`) — never
   send; they press send.

## Honesty + determinism (non-negotiable)
- **CONVERGED-only, re-verified now.** The judgment gate is the run record's typed verdict
  (ship consumes it — it never self-approves a checkpoint; `/harness-run` does that on human
  sign-off). The deterministic gate is re-run against the *exact bytes shipping*, so a doc
  hand-edited after sign-off, or gone stale, cannot leak. No `--config`? Pass `--trust-run`
  only with eyes open — the package records `reverified: false`.
- **The shared file carries its own proof.** The provenance cover states verdict, re-verify
  result, evaluator score, source + as_of, and the same honest caveat the verifier makes:
  **"faithful to the snapshot, not 'true about the business.'"** A shared PDF should never
  read as more certain than the gate that produced it.
- **Deterministic package.** `--now` stamps the ship date; the `.html`/`.eml` carry no clock,
  no randomness (fixed MIME boundaries) — re-shipping the same inputs yields byte-identical
  output, so a shared artifact stays reproducible.
- **Nothing auto-published.** ship writes local files only. The outward step (send / post /
  upload) is always a separate human act — the same AWAITING_HUMAN discipline the harness uses
  for irreversible outputs.

## Integration
- **Comes right after `/harness-run`:** run → green verdict → **ship**. Reads `runs/<id>.json`
  + `harness.config.json`; writes only into `ship/`.
- **Mirror of `/harness-pull`:** pull freezes verified data *in*; ship packages verified
  results *out*. Together they bookend a cycle: `/harness-pull → /harness-run → /harness-ship`.
- The **`/harness`** conductor offers this as the final "share it" step once a run is CONVERGED.

> Office analog of gstack's `/ship`: gstack ships verified **code** to a PR; `/harness-ship`
> ships a verified **deliverable** to a PDF/email — and both refuse to ship what hasn't passed
> the gate. Here, "done" was decided by two gates; "shared" re-checks them at the door.
