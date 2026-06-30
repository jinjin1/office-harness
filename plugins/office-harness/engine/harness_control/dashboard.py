"""Generate a self-contained dashboard.html from runs/*.json.

Storage/presentation split: this reads ONLY the run records. Color is driven by
the typed verdict (CONVERGED is the only green) — never by verifier_exit — so a
run that passes the deterministic gate but stalls the judgment gate, hits a
budget cap, or awaits a human is visibly NOT done.

대시보드는 runs/*.json만 읽는다. 색상은 verdict로 구동 — CONVERGED만 green.

CLI:  python -m harness_control.dashboard <runs_dir> [-o dashboard.html]
                                          [--title "..."] [--now YYYY-MM-DD]
"""

from __future__ import annotations

import argparse
import datetime as _dt
import html
import json
import sys
from pathlib import Path

VERDICT_CLASS = {
    "CONVERGED": "ok", "CAPPED": "warn",
    "ESCALATE": "bad", "AWAITING_HUMAN": "human",
}
_COLORS = {"ok": "#1a7f37", "warn": "#9a6700", "bad": "#cf222e", "human": "#8250df"}


def load_runs(runs_dir):
    runs = []
    for p in sorted(Path(runs_dir).glob("*.json")):
        try:
            runs.append(json.loads(p.read_text(encoding="utf-8")))
        except json.JSONDecodeError:
            continue
    runs.sort(key=lambda r: str(r.get("timestamp") or r.get("run_id") or ""))
    return runs


def _esc(x):
    return html.escape(str(x))


def _verdict_pill(verdict):
    cls = VERDICT_CLASS.get(verdict, "warn")
    return f'<span class="pill {cls}">{_esc(verdict or "—")}</span>'


def _provenance_badge(p):
    if not p:
        return '<span class="muted">—</span>'
    return (f'<span class="badge">{p.get("recomputed", 0)} recomputed · '
            f'{p.get("copied", 0)} copied · '
            f'{p.get("definition_dependent", 0)} def-dep</span>')


def _freshness(sources):
    if not sources:
        return '<span class="muted">—</span>'
    stale = [s for s in sources if s.get("fresh") is False]
    if stale:
        names = ", ".join(_esc(s.get("path", "?")) for s in stale)
        return f'<span class="badge bad-bg">stale: {names}</span>'
    return f'<span class="badge ok-bg">{len(sources)} fresh</span>'


def _budget(run):
    bits = []
    for label, used, cap in (("loops", run.get("loop_count"), run.get("loops_cap")),
                             ("cost", run.get("cost"), run.get("cost_cap")),
                             ("time", run.get("time_s"), run.get("time_cap"))):
        if used is None and cap is None:
            continue
        at_cap = cap is not None and used is not None and used >= cap
        cls = " at-cap" if at_cap else ""
        bits.append(f'<span class="meter{cls}">{label} {used if used is not None else "?"}'
                    f'/{cap if cap is not None else "∞"}</span>')
    return " ".join(bits) or '<span class="muted">—</span>'


def _sparkline(runs):
    if not runs:
        return ""
    bw, gap, h = 26, 6, 60
    bars = []
    for i, r in enumerate(runs):
        ev = (r.get("eval") or {})
        total, mx = ev.get("total"), ev.get("max") or 8
        frac = (total / mx) if (total is not None and mx) else 0.06
        bh = max(3, round(frac * h))
        color = _COLORS[VERDICT_CLASS.get(r.get("verdict"), "warn")]
        x = i * (bw + gap)
        bars.append(
            f'<rect x="{x}" y="{h - bh}" width="{bw}" height="{bh}" '
            f'rx="3" fill="{color}"><title>{_esc(r.get("run_id"))}: '
            f'{_esc(r.get("verdict"))} · eval {total}/{mx}</title></rect>')
    width = len(runs) * (bw + gap)
    return (f'<svg viewBox="0 0 {width} {h}" width="{width}" height="{h}" '
            f'role="img" aria-label="eval totals by run">{"".join(bars)}</svg>')


def render(runs, *, title="office-harness", now=None):
    n = len(runs)
    counts = {k: 0 for k in ("CONVERGED", "CAPPED", "ESCALATE", "AWAITING_HUMAN")}
    for r in runs:
        counts[r.get("verdict")] = counts.get(r.get("verdict"), 0) + 1
    pass_rate = round(100 * counts["CONVERGED"] / n) if n else 0
    esc_rate = round(100 * (counts["ESCALATE"] + counts["AWAITING_HUMAN"]) / n) if n else 0
    latest = runs[-1] if runs else None
    human_queue = [r for r in runs if r.get("verdict") == "AWAITING_HUMAN"]

    rows = "".join(
        f"<tr>"
        f"<td class='mono'>{_esc(r.get('run_id'))}</td>"
        f"<td>{_verdict_pill(r.get('verdict'))}<div class='muted small'>"
        f"{_esc(r.get('verdict_reason', ''))}</div></td>"
        f"<td class='center'>{_esc(r.get('verifier_exit'))}</td>"
        f"<td class='center'>{_eval_cell(r)}</td>"
        f"<td>{_provenance_badge(r.get('provenance_summary'))}</td>"
        f"<td>{_freshness(r.get('sources'))}</td>"
        f"<td>{_budget(r)}</td>"
        f"</tr>"
        for r in reversed(runs)
    ) or "<tr><td colspan='7' class='muted center'>no runs yet</td></tr>"

    queue_html = ""
    if human_queue:
        items = "".join(
            f"<li><span class='mono'>{_esc(r.get('run_id'))}</span> — "
            f"{_esc(r.get('verdict_reason', 'awaiting sign-off'))}</li>"
            for r in human_queue)
        queue_html = (f"<section class='card human-card'><h2>⏳ Human queue "
                      f"({len(human_queue)})</h2><ul>{items}</ul></section>")

    gen = f"<div class='muted small'>generated {_esc(now)}</div>" if now else ""
    latest_pill = _verdict_pill(latest.get("verdict")) if latest else "—"

    return _TEMPLATE.format(
        title=_esc(title), gen=gen, latest_pill=latest_pill,
        n=n, pass_rate=pass_rate, esc_rate=esc_rate,
        converged=counts["CONVERGED"], capped=counts["CAPPED"],
        escalate=counts["ESCALATE"], awaiting=counts["AWAITING_HUMAN"],
        sparkline=_sparkline(runs), queue=queue_html, rows=rows,
    )


def _eval_cell(r):
    ev = r.get("eval") or {}
    if ev.get("total") is None:
        return "<span class='muted'>—</span>"
    floor = "" if ev.get("honesty_floor_met", True) else " ⚠️"
    return f"{_esc(ev['total'])}/{_esc(ev.get('cutoff', '?'))}{floor}"


_TEMPLATE = """<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{title} — harness dashboard</title>
<style>
  :root {{ --ok:#1a7f37; --warn:#9a6700; --bad:#cf222e; --human:#8250df;
           --bg:#fff; --fg:#1f2328; --muted:#656d76; --line:#d0d7de; --card:#f6f8fa; }}
  @media (prefers-color-scheme: dark) {{
    :root {{ --bg:#0d1117; --fg:#e6edf3; --muted:#8b949e; --line:#30363d; --card:#161b22; }} }}
  * {{ box-sizing:border-box; }}
  body {{ margin:0; padding:24px; background:var(--bg); color:var(--fg);
          font:14px/1.5 -apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif; }}
  h1 {{ font-size:20px; margin:0 0 2px; }} h2 {{ font-size:15px; margin:0 0 10px; }}
  .row {{ display:flex; gap:16px; flex-wrap:wrap; align-items:flex-start; }}
  .card {{ background:var(--card); border:1px solid var(--line); border-radius:10px;
           padding:16px; margin-bottom:16px; }}
  .stats {{ display:flex; gap:24px; flex-wrap:wrap; }}
  .stat .num {{ font-size:26px; font-weight:700; }} .stat .lbl {{ color:var(--muted); font-size:12px; }}
  .pill {{ display:inline-block; padding:2px 10px; border-radius:999px; color:#fff;
           font-weight:600; font-size:12px; }}
  .pill.ok {{ background:var(--ok); }} .pill.warn {{ background:var(--warn); }}
  .pill.bad {{ background:var(--bad); }} .pill.human {{ background:var(--human); }}
  table {{ width:100%; border-collapse:collapse; }}
  th,td {{ text-align:left; padding:8px 10px; border-bottom:1px solid var(--line); vertical-align:top; }}
  th {{ color:var(--muted); font-weight:600; font-size:12px; text-transform:uppercase; letter-spacing:.03em; }}
  .mono {{ font-family:ui-monospace,SFMono-Regular,Menlo,monospace; font-size:12px; }}
  .center {{ text-align:center; }} .small {{ font-size:11px; }} .muted {{ color:var(--muted); }}
  .badge {{ font-size:11px; padding:2px 8px; border-radius:6px; border:1px solid var(--line); }}
  .ok-bg {{ background:rgba(26,127,55,.12); }} .bad-bg {{ background:rgba(207,34,46,.12); }}
  .meter {{ font-size:11px; padding:1px 6px; border-radius:5px; background:rgba(0,0,0,.05);
            border:1px solid var(--line); }}
  .meter.at-cap {{ color:#fff; background:var(--warn); border-color:var(--warn); }}
  .human-card {{ border-color:var(--human); }}
  ul {{ margin:6px 0 0; padding-left:18px; }} li {{ margin:3px 0; }}
</style></head>
<body>
  <div class="row" style="justify-content:space-between">
    <div><h1>{title}</h1>{gen}</div>
    <div>latest: {latest_pill}</div>
  </div>
  <section class="card"><div class="stats">
    <div class="stat"><div class="num">{n}</div><div class="lbl">runs</div></div>
    <div class="stat"><div class="num">{pass_rate}%</div><div class="lbl">CONVERGED</div></div>
    <div class="stat"><div class="num">{esc_rate}%</div><div class="lbl">escalation rate</div></div>
    <div class="stat"><div class="num">{converged}/{capped}/{escalate}/{awaiting}</div>
      <div class="lbl">conv / cap / esc / human</div></div>
    <div class="stat">{sparkline}<div class="lbl">eval total by run</div></div>
  </div></section>
  {queue}
  <section class="card"><h2>Runs</h2>
  <table><thead><tr><th>run</th><th>verdict</th><th>verifier</th><th>eval</th>
    <th>provenance</th><th>freshness</th><th>budget</th></tr></thead>
    <tbody>{rows}</tbody></table>
  </section>
  <p class="muted small">CONVERGED is the only green. CAPPED / ESCALATE /
   AWAITING_HUMAN are never rendered as done. Color = typed verdict, not verifier exit.</p>
</body></html>"""


def main(argv=None):
    ap = argparse.ArgumentParser(prog="harness_control.dashboard")
    ap.add_argument("runs_dir", help="directory of runs/*.json")
    ap.add_argument("-o", "--out", default="dashboard.html")
    ap.add_argument("--title", default="office-harness")
    ap.add_argument("--now", default=None, help="optional 'generated at' stamp")
    args = ap.parse_args(argv)
    runs = load_runs(args.runs_dir)
    Path(args.out).write_text(render(runs, title=args.title, now=args.now),
                              encoding="utf-8")
    print(f"wrote {args.out} ({len(runs)} run(s))")
    return 0


if __name__ == "__main__":
    sys.exit(main())
