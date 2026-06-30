"""Package a VERIFIED deliverable for sharing — the last mile, gated.

`/harness-ship` is the office analog of gstack's `/ship`: gstack ships verified
*code* to a PR; this ships a verified *deliverable* to a shareable PDF/email. The
whole point is the **gate** — it refuses to package anything that isn't done.

Two gates are re-established AT SHIP TIME, so a deliverable that was green an hour
ago but has since drifted (or was hand-edited after sign-off) cannot leak out:

  A. judgment gate   — the run record's typed verdict must be CONVERGED. AWAITING_
                       HUMAN / CAPPED / ESCALATE are NOT shippable. (ship consumes a
                       finalized verdict; it never adjudicates the checkpoint itself —
                       /harness-run does that when a human signs off.)
  B. determinism gate — re-run the declarative verifier against the EXACT bytes being
                       shipped (``--config``). Must be exit 0 now. If the run record
                       carries an ``output_sha256``, it must also match the artifact
                       (identity bind). No config and no ``--trust-run`` → ESCALATE
                       (never ship on an unchecked artifact silently).

Outputs (all stdlib + deterministic — no clock/network/randomness; ``--now`` stamps):
  <name>.html         self-contained, print-ready (Cmd-P → Save as PDF), with a
                      provenance cover so the shared file carries its own proof.
  <name>.eml          an RFC-5322 email DRAFT (HTML body, optional PDF attachment).
                      A draft — never sent. The human presses send.
  ship-manifest.json  audit record: what shipped, on what verdict, with what hashes.

PDF rendering is intentionally NOT here: it needs a renderer (non-deterministic), so
the skill layer converts <name>.html → .pdf best-effort and passes it back via --pdf.

출고는 게이트다. CONVERGED 인 산출물만, 출고 시점에 다시 검증(변조 방지)해서,
공유용 HTML + 이메일 *초안* + 감사 매니페스트로 포장한다. 전송은 사람이 한다.

Exit: 0 shipped · 1 BLOCKED-fixable (re-verify still fixable → re-run the loop) ·
      2 BLOCKED-escalate (verdict not CONVERGED / identity mismatch / can't re-verify).
"""

from __future__ import annotations

import argparse
import datetime as _dt
import email.utils
import hashlib
import html as _html
import json
import re
import sys
from email.message import EmailMessage
from pathlib import Path

from . import __version__
from .runrecord import CONVERGED

# Mirror the verifier's exit-code discipline (0 clean / 1 fixable / 2 escalate).
SHIPPED, BLOCKED_FIXABLE, BLOCKED_ESCALATE = 0, 1, 2
_RULE = "─" * 60
_VERDICT = {
    SHIPPED: "✅ exit 0 — SHIPPED (gate green; package written)",
    BLOCKED_FIXABLE: "⚠️  exit 1 — BLOCKED (artifact still fixable — re-run /harness-run, then ship)",
    BLOCKED_ESCALATE: "⛔ exit 2 — BLOCKED (not shippable — human/loop decision needed; do NOT auto-ship)",
}


# ── hashing ──────────────────────────────────────────────────────────────────
def _sha256_bytes(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def _sha256_text(s: str) -> str:
    return _sha256_bytes(s.encode("utf-8"))


# ── the gate ─────────────────────────────────────────────────────────────────
def gate(record, artifact_text, *, config=None, base_dir=None, now=None,
         trust_run=False):
    """Decide whether this artifact may ship. Pure: no IO, fully reproducible.

    Returns a dict: ``{exit, shippable, reasons[], verdict, reverified,
    reverify_exit, identity}``. ``exit`` follows the 0/1/2 discipline above.
    """
    reasons = []
    verdict = (record or {}).get("verdict")

    # A. judgment gate — only CONVERGED is done.
    if verdict != CONVERGED:
        reasons.append(
            f"judgment gate: verdict is {verdict!r}, not CONVERGED — "
            + {
                "AWAITING_HUMAN": "finalize the human sign-off via /harness-run first",
                "CAPPED": "the run hit a budget cap before converging",
                "ESCALATE": "the run escalated; a human must resolve it",
            }.get(verdict, "the run is not done"))
        # AWAITING_HUMAN/CAPPED/ESCALATE all need a human/loop, not an auto-retry.
        return _verdict_result(BLOCKED_ESCALATE, False, reasons, verdict,
                               None, None, "n/a")

    # B1. identity bind — if the record fingerprinted its output, it must match.
    identity = "unbound (record predates output hash)"
    rec_hash = (record or {}).get("output_sha256")
    if rec_hash:
        actual = _sha256_text(artifact_text)
        if actual != rec_hash:
            reasons.append(
                "identity gate: artifact sha256 does not match the verified run "
                f"record (record {rec_hash[:12]}… vs file {actual[:12]}…) — this is "
                "not the deliverable that was verified")
            return _verdict_result(BLOCKED_ESCALATE, False, reasons, verdict,
                                   None, None, "MISMATCH")
        identity = f"bound (sha256 {actual[:12]}… matches the record)"
        reasons.append(f"identity gate: {identity}")

    # B2. determinism gate, re-established now against the exact bytes shipping.
    reverified, reverify_exit = None, None
    if config is not None:
        reverify_exit = _reverify(config, artifact_text, base_dir, now)
        reverified = reverify_exit == SHIPPED
        if reverify_exit == 1:
            reasons.append("determinism gate: re-verify is exit 1 (FIXABLE) — the "
                           "artifact drifted since it was verified; re-run the loop")
            return _verdict_result(BLOCKED_FIXABLE, False, reasons, verdict,
                                   reverified, reverify_exit, identity)
        if reverify_exit == 2:
            reasons.append("determinism gate: re-verify is exit 2 (ESCALATE) — the "
                           "artifact no longer passes the verifier")
            return _verdict_result(BLOCKED_ESCALATE, False, reasons, verdict,
                                   reverified, reverify_exit, identity)
        reasons.append("determinism gate: re-verified exit 0 against the shipping bytes")
    elif trust_run:
        reasons.append("determinism gate: SKIPPED (--trust-run) — shipping on the run "
                       "record's word; the exact bytes were NOT re-checked")
    else:
        # No silent pass: can't confirm the deterministic gate → escalate.
        reasons.append("determinism gate: cannot re-verify (no --config) and "
                       "--trust-run not set — refusing to ship an unchecked artifact")
        return _verdict_result(BLOCKED_ESCALATE, False, reasons, verdict,
                               None, None, identity)

    reasons.insert(0, "judgment gate: verdict CONVERGED")
    return _verdict_result(SHIPPED, True, reasons, verdict, reverified,
                           reverify_exit, identity)


def _verdict_result(exit_code, shippable, reasons, verdict, reverified,
                    reverify_exit, identity):
    return {"exit": exit_code, "shippable": shippable, "reasons": reasons,
            "verdict": verdict, "reverified": reverified,
            "reverify_exit": reverify_exit, "identity": identity}


def _reverify(config, artifact_text, base_dir, now):
    """Run the declarative verifier in-process against the shipping bytes.

    Imported lazily so harness_control stays usable even if a slim deploy ever
    omits harness_verify; a missing engine is an honest ESCALATE, not a crash.
    """
    try:
        from harness_verify.engine import run_checks
        from harness_verify.checks.base import OK
    except Exception:  # pragma: no cover - engine always vendored alongside
        return BLOCKED_ESCALATE
    try:
        results, config_findings = run_checks(
            config, artifact_text, Path(base_dir or "."), now)
        sev = [r.severity() for r in results] + [f.severity for f in config_findings]
        return max(sev) if sev else OK
    except Exception:
        # Invariant: never crash the gate — an unrunnable check is ESCALATE.
        return BLOCKED_ESCALATE


# ── markdown → HTML (compact, defensive; presentation only, never gates) ──────
# A link's URL scheme is allowlisted before it becomes an href. The deliverable
# body is agent output derived from connector data (Gmail/Slack/Notion), which is
# attacker-influenceable, and the shipped .html is opened/forwarded by humans — so
# a markdown link must not smuggle a javascript:/data: URL into the share package.
_URL_SCHEME = re.compile(r"^([a-z][a-z0-9+.\-]*):", re.I)
_SAFE_SCHEMES = ("http", "https", "mailto")


def _safe_link(m):
    """Render a markdown link only if its scheme is safe; else keep the text, drop
    the anchor. ``text``/``url`` are already HTML-escaped (see ``_inline``)."""
    text, url = m.group(1), m.group(2)
    # Browsers ignore embedded control/space chars when sniffing the scheme
    # (e.g. ``java\tscript:``), so strip them before the allowlist check.
    probe = re.sub(r"[\x00-\x20]", "", url)
    sch = _URL_SCHEME.match(probe)
    if sch and sch.group(1).lower() not in _SAFE_SCHEMES:
        return text
    return f'<a href="{url}">{text}</a>'


_INLINE = (
    (re.compile(r"\*\*(.+?)\*\*"), r"<strong>\1</strong>"),
    (re.compile(r"`([^`]+?)`"), r"<code>\1</code>"),
    (re.compile(r"(?<![\w*])\*(?!\s)(.+?)(?<!\s)\*(?![\w*])"), r"<em>\1</em>"),
    (re.compile(r"\[([^\]]+?)\]\(([^)]+?)\)"), _safe_link),
)


def _inline(text):
    out = _html.escape(text)
    for pat, repl in _INLINE:
        out = pat.sub(repl, out)
    return out


def _md_to_html(md: str) -> str:
    """A small, total markdown renderer for the deliverable body: headings, lists,
    tables, blockquotes, rules, paragraphs, inline emphasis. Defensive — any
    surprise degrades to escaped text, never an exception (rendering isn't a gate)."""
    try:
        return _render_blocks(md)
    except Exception:  # pragma: no cover - belt and suspenders
        return f"<pre>{_html.escape(md)}</pre>"


def _render_blocks(md):
    lines = md.replace("\r\n", "\n").split("\n")
    html_parts, i, n = [], 0, len(lines)
    para = []

    def flush_para():
        if para:
            html_parts.append("<p>" + "<br>".join(_inline(x) for x in para) + "</p>")
            para.clear()

    while i < n:
        line = lines[i]
        stripped = line.strip()

        if not stripped:                                   # blank → paragraph break
            flush_para(); i += 1; continue

        m = re.match(r"^(#{1,6})\s+(.*)$", line)           # heading
        if m:
            flush_para()
            lvl = len(m.group(1))
            html_parts.append(f"<h{lvl}>{_inline(m.group(2).strip())}</h{lvl}>")
            i += 1; continue

        if re.match(r"^(-{3,}|\*{3,}|_{3,})$", stripped):  # horizontal rule
            flush_para(); html_parts.append("<hr>"); i += 1; continue

        if stripped.startswith("|"):                       # table block
            flush_para()
            tbl, j = [], i
            while j < n and lines[j].strip().startswith("|"):
                tbl.append(lines[j]); j += 1
            html_parts.append(_render_table(tbl)); i = j; continue

        if stripped.startswith(">"):                       # blockquote block
            flush_para()
            quote, j = [], i
            while j < n and lines[j].strip().startswith(">"):
                quote.append(re.sub(r"^\s*>\s?", "", lines[j])); j += 1
            html_parts.append("<blockquote>"
                              + "<br>".join(_inline(x) for x in quote)
                              + "</blockquote>")
            i = j; continue

        if re.match(r"^\s*[-*+]\s+", line):                # unordered list
            flush_para()
            items, j = [], i
            while j < n and re.match(r"^\s*[-*+]\s+", lines[j]):
                items.append(re.sub(r"^\s*[-*+]\s+", "", lines[j])); j += 1
            html_parts.append("<ul>" + "".join(f"<li>{_inline(x)}</li>"
                                                for x in items) + "</ul>")
            i = j; continue

        if re.match(r"^\s*\d+\.\s+", line):                # ordered list
            flush_para()
            items, j = [], i
            while j < n and re.match(r"^\s*\d+\.\s+", lines[j]):
                items.append(re.sub(r"^\s*\d+\.\s+", "", lines[j])); j += 1
            html_parts.append("<ol>" + "".join(f"<li>{_inline(x)}</li>"
                                                for x in items) + "</ol>")
            i = j; continue

        para.append(stripped); i += 1                      # plain paragraph text

    flush_para()
    return "\n".join(html_parts)


def _split_row(row):
    cells = row.strip().strip("|").split("|")
    return [c.strip() for c in cells]


def _render_table(rows):
    if not rows:
        return ""
    header = _split_row(rows[0])
    body = rows[1:]
    # drop the |---|---| separator row if present
    if body and re.match(r"^[\s|:-]+$", body[0]):
        body = body[1:]
    thead = "<tr>" + "".join(f"<th>{_inline(c)}</th>" for c in header) + "</tr>"
    trs = "".join("<tr>" + "".join(f"<td>{_inline(c)}</td>" for c in _split_row(r))
                  + "</tr>" for r in body)
    return f"<table><thead>{thead}</thead><tbody>{trs}</tbody></table>"


# ── HTML document (provenance cover + rendered deliverable) ───────────────────
def render_html(artifact_text, *, record, gate_result, title=None, now=None):
    """A self-contained, print-ready HTML doc. The cover carries the proof of
    verification so the shared file is self-attesting; @media print drops it to a
    clean light layout for Cmd-P → Save as PDF."""
    rec = record or {}
    title = title or _first_heading(artifact_text) or rec.get("role_type") or "deliverable"
    body = _md_to_html(artifact_text)
    cover = _cover(rec, gate_result, now)
    return _DOC.format(title=_html.escape(str(title)), cover=cover, body=body)


def _first_heading(md):
    for line in md.splitlines():
        m = re.match(r"^#\s+(.*)$", line.strip())
        if m:
            return m.group(1).strip()
    return None


def _cover(rec, gate_result, now):
    ev = rec.get("eval") or {}
    eval_bits = ""
    if ev.get("total") is not None:
        floor = "" if ev.get("honesty_floor_met", True) else " · ⚠ honesty floor"
        eval_bits = (f"<span class='kv'><b>evaluator</b> {_html.escape(str(ev.get('total')))}"
                     f"/{_html.escape(str(ev.get('max', '?')))} ≥ cutoff "
                     f"{_html.escape(str(ev.get('cutoff', '?')))}{floor}</span>")
    rv = gate_result.get("reverified")
    verifier_txt = ("re-verified exit 0 (this file)" if rv else
                    "trusted run record (not re-checked)" if rv is False else
                    f"exit {rec.get('verifier_exit')}")
    src = rec.get("sources") or []
    src_txt = " · ".join(f"{_html.escape(str(s.get('path')))} @ {_html.escape(str(s.get('as_of')))}"
                         for s in src) or "—"
    return _COVER.format(
        run_id=_html.escape(str(rec.get("run_id", "—"))),
        verifier=_html.escape(verifier_txt),
        eval_bits=eval_bits,
        identity=_html.escape(str(gate_result.get("identity", "—"))),
        sources=src_txt,
        when=_html.escape(str(now or rec.get("timestamp") or "—")),
    )


# ── email draft (RFC 5322, deterministic — a draft, never sent) ───────────────
def build_eml(html_body, *, subject, to=None, sender=None, plaintext=None,
              run_id="run", seed="0", now=None, pdf_path=None):
    """A send-ready email DRAFT as bytes. Deterministic: fixed MIME boundaries (no
    random), Date/Message-ID only from explicit inputs (no clock). Never sends —
    the user opens the .eml and presses send themselves."""
    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = sender or "<your-name@example.com>"
    msg["To"] = to or "<recipient@example.com>"
    msg["Message-ID"] = f"<oh-ship-{run_id}-{seed[:12]}@office-harness>"
    if now:
        try:
            dt = _dt.datetime.strptime(str(now)[:10], "%Y-%m-%d").replace(
                tzinfo=_dt.timezone.utc)
            msg["Date"] = email.utils.format_datetime(dt)
        except ValueError:
            pass
    msg.set_content(plaintext or "This deliverable is best viewed as HTML.")
    msg.add_alternative(html_body, subtype="html")
    if pdf_path:
        p = Path(pdf_path)
        if p.exists():
            msg.add_attachment(p.read_bytes(), maintype="application",
                               subtype="pdf", filename=p.name)
    _force_boundaries(msg, seed)
    return msg.as_bytes()


def _force_boundaries(msg, seed):
    """Replace random MIME boundaries with deterministic ones (determinism invariant)."""
    idx = 0
    for part in msg.walk():
        if part.is_multipart():
            part.set_boundary(f"=_oh_{seed[:16]}_{idx}_")
            idx += 1


# ── orchestration ────────────────────────────────────────────────────────────
def ship(artifact_path, record, *, config=None, base_dir=None, out_dir=None,
         now=None, trust_run=False, title=None, subject=None, to=None,
         sender=None, pdf_path=None):
    """Run the gate; on a green gate, write the share package. Returns a result
    dict (also the shape emitted by ``--json``). Writes nothing when blocked."""
    artifact_path = Path(artifact_path)
    artifact_text = artifact_path.read_text(encoding="utf-8")
    g = gate(record, artifact_text, config=config, base_dir=base_dir, now=now,
             trust_run=trust_run)

    result = {"exit": g["exit"], "shippable": g["shippable"],
              "verdict": g["verdict"], "reasons": g["reasons"],
              "reverified": g["reverified"], "identity": g["identity"],
              "artifact": str(artifact_path), "outputs": [], "engine_version": __version__}
    if not g["shippable"]:
        return result

    rec = record or {}
    name = artifact_path.stem
    # default the package next to the harness root (sibling of runs/ and data/),
    # i.e. the config's dir; fall back to the artifact's dir when no config is given.
    default_out = (Path(base_dir) / "ship") if base_dir else (artifact_path.parent / "ship")
    out = Path(out_dir or default_out)
    out.mkdir(parents=True, exist_ok=True)
    sha = _sha256_text(artifact_text)

    doc = render_html(artifact_text, record=rec, gate_result=g, title=title, now=now)
    html_path = out / f"{name}.html"
    html_path.write_text(doc, encoding="utf-8")

    subj = subject or title or _first_heading(artifact_text) or \
        f"{rec.get('role_type', 'deliverable')} — {rec.get('run_id', name)}"
    eml = build_eml(doc, subject=subj, to=to, sender=sender, plaintext=artifact_text,
                    run_id=str(rec.get("run_id", name)), seed=sha, now=now,
                    pdf_path=pdf_path)
    eml_path = out / f"{name}.eml"
    eml_path.write_bytes(eml)

    outputs = [_out_rec(html_path, "html"), _out_rec(eml_path, "eml")]
    if pdf_path and Path(pdf_path).exists():
        outputs.append(_out_rec(Path(pdf_path), "pdf"))

    manifest = {
        "run_id": rec.get("run_id"), "role_type": rec.get("role_type"),
        "shipped_at": now, "verdict": g["verdict"],
        "gate": {"verdict": g["verdict"], "identity": g["identity"],
                 "reverified": g["reverified"], "reverify_exit": g["reverify_exit"]},
        "artifact": {"path": str(artifact_path), "sha256": sha},
        "email": {"to": to or "<recipient@example.com>",
                  "from": sender or "<your-name@example.com>", "subject": subj},
        "outputs": outputs, "engine_version": __version__,
    }
    manifest_path = out / "ship-manifest.json"
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2),
                             encoding="utf-8")

    result["outputs"] = outputs + [_out_rec(manifest_path, "manifest")]
    result["out_dir"] = str(out)
    result["subject"] = subj
    return result


def _out_rec(path, kind):
    return {"path": str(path), "kind": kind, "sha256": _sha256_bytes(path.read_bytes())}


# ── CLI ──────────────────────────────────────────────────────────────────────
def main(argv=None) -> int:
    ap = argparse.ArgumentParser(
        prog="harness_control.ship",
        description="Package a CONVERGED deliverable for sharing (gated).")
    ap.add_argument("artifact", help="the verified deliverable (markdown) to ship")
    ap.add_argument("--run", required=True, help="path to its runs/<id>.json run record")
    ap.add_argument("--config", default=None,
                    help="harness.config.json — re-verify the shipping bytes (strongly recommended)")
    ap.add_argument("--out", default=None, help="output dir (default: <artifact_dir>/ship)")
    ap.add_argument("--now", default=None, help="deterministic ship date (YYYY-MM-DD)")
    ap.add_argument("--trust-run", action="store_true",
                    help="ship without re-verifying (records reverified=false; not recommended)")
    ap.add_argument("--title", default=None, help="document / email title")
    ap.add_argument("--subject", default=None, help="email subject (default: title)")
    ap.add_argument("--to", default=None, help="email recipient (left as a placeholder if omitted)")
    ap.add_argument("--from", dest="sender", default=None, help="email sender")
    ap.add_argument("--pdf", default=None, help="a rendered PDF to attach to the .eml")
    ap.add_argument("--json", action="store_true", help="emit a machine-readable result")
    args = ap.parse_args(argv)

    run_path, art_path = Path(args.run), Path(args.artifact)
    if not run_path.exists():
        print(f"⛔ run record not found: {run_path}", file=sys.stderr)
        return BLOCKED_ESCALATE
    if not art_path.exists():
        print(f"⛔ artifact not found: {art_path}", file=sys.stderr)
        return BLOCKED_ESCALATE
    try:
        record = json.loads(run_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        print(f"⛔ invalid JSON in run record {run_path}: {exc}", file=sys.stderr)
        return BLOCKED_ESCALATE

    config, base_dir = None, None
    if args.config:
        cfg_path = Path(args.config)
        if not cfg_path.exists():
            print(f"⛔ config not found: {cfg_path}", file=sys.stderr)
            return BLOCKED_ESCALATE
        try:
            config = json.loads(cfg_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            print(f"⛔ invalid JSON in config {cfg_path}: {exc}", file=sys.stderr)
            return BLOCKED_ESCALATE
        base_dir = cfg_path.parent

    result = ship(art_path, record, config=config, base_dir=base_dir,
                  out_dir=args.out, now=args.now, trust_run=args.trust_run,
                  title=args.title, subject=args.subject, to=args.to,
                  sender=args.sender, pdf_path=args.pdf)

    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return result["exit"]

    _print_human(args, result)
    return result["exit"]


def _print_human(args, result):
    print(f"harness-ship · {args.artifact}")
    print(f"run record: {args.run}  |  verdict: {result['verdict']}")
    print(_RULE)
    for r in result["reasons"]:
        print(f"  · {r}")
    if result["shippable"]:
        print(_RULE)
        print(f"wrote {result.get('out_dir')}:")
        for o in result["outputs"]:
            print(f"  {o['kind']:9} {o['path']}  ({o['sha256'][:12]}…)")
        print(f"\nemail subject: {result.get('subject')}")
        print("note: the .eml is a DRAFT — open it and press send yourself.")
    print(f"\nVERDICT: {_VERDICT[result['exit']]}")


# ── self-contained HTML templates (CSS shared with the dashboard) ─────────────
_COVER = """  <section class="cover">
    <div class="badge-ok">✓ VERIFIED · CONVERGED</div>
    <div class="prov">
      <span class="kv"><b>run</b> {run_id}</span>
      <span class="kv"><b>verifier</b> {verifier}</span>
      {eval_bits}
      <span class="kv"><b>identity</b> {identity}</span>
      <span class="kv"><b>source</b> {sources}</span>
      <span class="kv"><b>shipped</b> {when}</span>
    </div>
    <p class="honest">Certifies <b>faithful to the snapshot above</b>, not “true about
      the business.” Both gates (deterministic verifier + separated evaluator) passed;
      only CONVERGED runs reach this page.</p>
  </section>"""

_DOC = """<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{title}</title>
<style>
  :root {{ --ok:#1a7f37; --bg:#fff; --fg:#1f2328; --muted:#656d76; --line:#d0d7de; --card:#f6f8fa; }}
  @media (prefers-color-scheme: dark) {{
    :root {{ --bg:#0d1117; --fg:#e6edf3; --muted:#8b949e; --line:#30363d; --card:#161b22; }} }}
  * {{ box-sizing:border-box; }}
  body {{ margin:0 auto; max-width:760px; padding:32px 28px; background:var(--bg); color:var(--fg);
          font:15px/1.65 -apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif; }}
  h1 {{ font-size:24px; margin:.2em 0 .4em; }} h2 {{ font-size:18px; margin:1.4em 0 .5em; }}
  h3 {{ font-size:15px; margin:1.2em 0 .4em; }}
  p {{ margin:.6em 0; }} ul,ol {{ margin:.5em 0; padding-left:24px; }} li {{ margin:.25em 0; }}
  code {{ font-family:ui-monospace,SFMono-Regular,Menlo,monospace; font-size:.88em;
          background:var(--card); padding:1px 5px; border-radius:5px; }}
  blockquote {{ margin:.8em 0; padding:.4em 14px; border-left:3px solid var(--line);
                color:var(--muted); }}
  hr {{ border:0; border-top:1px solid var(--line); margin:1.6em 0; }}
  table {{ width:100%; border-collapse:collapse; margin:1em 0; font-size:14px; }}
  th,td {{ text-align:left; padding:7px 10px; border:1px solid var(--line); }}
  th {{ background:var(--card); font-weight:600; }}
  .cover {{ border:1px solid var(--line); border-left:4px solid var(--ok); border-radius:10px;
            background:var(--card); padding:16px 18px; margin-bottom:28px; }}
  .badge-ok {{ display:inline-block; background:var(--ok); color:#fff; font-weight:700;
               font-size:12px; letter-spacing:.04em; padding:3px 12px; border-radius:999px; }}
  .prov {{ display:flex; flex-wrap:wrap; gap:6px 16px; margin:12px 0 8px; }}
  .kv {{ font-size:12px; color:var(--fg); }} .kv b {{ color:var(--muted); font-weight:600; }}
  .honest {{ font-size:12px; color:var(--muted); margin:6px 0 0; }}
  @media print {{
    :root {{ --bg:#fff; --fg:#1f2328; --muted:#555; --line:#bbb; --card:#f4f4f4; }}
    body {{ max-width:none; padding:0; font-size:12pt; }}
    .cover {{ break-inside:avoid; }} h1,h2,h3 {{ break-after:avoid; }}
    table,blockquote {{ break-inside:avoid; }}
  }}
</style></head>
<body>
{cover}
{body}
</body></html>"""


if __name__ == "__main__":
    sys.exit(main())
