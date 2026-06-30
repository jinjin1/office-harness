"""Tests for the control plane: panel, checkpoint, runrecord, dashboard, learn, ship."""

import email
import json
import tempfile
import unittest
from pathlib import Path

from harness_control import checkpoint, dashboard, learn, panel, runrecord, schedule, ship


class PanelTest(unittest.TestCase):
    def _scores(self, *triples):
        # each triple = (completeness, causality, honesty)
        return [{"breakdown": {"completeness": c, "causality": w, "honesty": h}}
                for (c, w, h) in triples]

    def test_pass_by_median(self):
        r = panel.aggregate(self._scores((2, 2, 2), (2, 1, 2), (2, 2, 2)),
                            cutoff=5, honesty_axis="honesty")
        self.assertEqual(r["gate"], "pass")
        self.assertEqual(r["axis_medians"]["causality"], 2)  # median of [2,1,2]

    def test_honesty_floor_rejects(self):
        r = panel.aggregate(self._scores((2, 2, 1), (2, 2, 0), (2, 2, 1)),
                            cutoff=4, honesty_axis="honesty", honesty_floor=2)
        self.assertEqual(r["gate"], "reject")
        self.assertFalse(r["honesty_floor_met"])

    def test_variance_inconclusive(self):
        r = panel.aggregate(self._scores((2, 0, 2), (2, 2, 2), (2, 1, 2)),
                            cutoff=4, honesty_axis="honesty")
        self.assertEqual(r["gate"], "inconclusive")  # causality spread = 2

    def test_below_cutoff_rejects(self):
        r = panel.aggregate(self._scores((1, 1, 2), (1, 1, 2), (0, 1, 2)),
                            cutoff=6, honesty_axis="honesty")
        self.assertEqual(r["gate"], "reject")

    def test_absent_honesty_axis_cannot_pass(self):
        # honesty axis configured but never scored → hard floor not met → reject
        scores = [{"breakdown": {"quality": 2}}, {"breakdown": {"quality": 2}},
                  {"breakdown": {"quality": 2}}]
        r = panel.aggregate(scores, cutoff=2, honesty_axis="honesty")
        self.assertEqual(r["gate"], "reject")
        self.assertFalse(r["honesty_floor_met"])

    def test_honesty_floor_disabled_when_axis_none(self):
        scores = [{"breakdown": {"quality": 2}}, {"breakdown": {"quality": 2}},
                  {"breakdown": {"quality": 2}}]
        r = panel.aggregate(scores, cutoff=2, honesty_axis=None)
        self.assertEqual(r["gate"], "pass")


class CheckpointTest(unittest.TestCase):
    def setUp(self):
        self.d = Path(tempfile.mkdtemp())

    def test_not_required(self):
        self.assertEqual(checkpoint.status(self.d, required=False)["status"],
                         "not-required")

    def test_required_missing_request_blocks(self):
        r = checkpoint.status(self.d, required=True)
        self.assertEqual(r["status"], "missing-request")
        self.assertTrue(r["blocking"])

    def test_awaiting_then_approved(self):
        (self.d / checkpoint.REQUEST_FILE).write_text("{}")
        self.assertEqual(checkpoint.status(self.d, required=True)["status"],
                         "awaiting-human")
        (self.d / checkpoint.SIGNOFF_FILE).write_text('{"decision":"approve","approver":"jin"}')
        r = checkpoint.status(self.d, required=True)
        self.assertEqual(r["status"], "approved")
        self.assertFalse(r["blocking"])

    def test_reject_blocks(self):
        (self.d / checkpoint.REQUEST_FILE).write_text("{}")
        (self.d / checkpoint.SIGNOFF_FILE).write_text('{"decision":"reject"}')
        r = checkpoint.status(self.d, required=True)
        self.assertEqual(r["status"], "reject")
        self.assertTrue(r["blocking"])


class VerdictTest(unittest.TestCase):
    def test_converged(self):
        v, _, sc = runrecord.compute_verdict(verifier_exit=0, eval_gate="pass")
        self.assertEqual(v, "CONVERGED")
        self.assertEqual(sc, "convergence")

    def test_verifier_escalate(self):
        v, _, _ = runrecord.compute_verdict(verifier_exit=2)
        self.assertEqual(v, "ESCALATE")

    def test_eval_inconclusive_escalates(self):
        v, _, _ = runrecord.compute_verdict(verifier_exit=0, eval_gate="inconclusive")
        self.assertEqual(v, "ESCALATE")

    def test_capped(self):
        v, _, _ = runrecord.compute_verdict(verifier_exit=1, eval_gate=None,
                                            budget_exhausted=True)
        self.assertEqual(v, "CAPPED")

    def test_checkpoint_overlay(self):
        v, _, _ = runrecord.compute_verdict(verifier_exit=0, eval_gate="pass",
                                            checkpoint_required=True,
                                            checkpoint_decision=None)
        self.assertEqual(v, "AWAITING_HUMAN")
        v2, _, _ = runrecord.compute_verdict(verifier_exit=0, eval_gate="pass",
                                             checkpoint_required=True,
                                             checkpoint_decision="approve")
        self.assertEqual(v2, "CONVERGED")

    def test_build_record(self):
        rec = runrecord.build(
            run_id="2026-W26", role_type="pm-metrics", contract_version="v1",
            verify_result={"exit": 0, "provenance": {"recomputed": 6},
                           "sources": [], "findings": []},
            eval_result=panel.aggregate(
                [{"breakdown": {"honesty": 2, "x": 2}}] * 3, cutoff=2,
                honesty_axis="honesty"),
        )
        self.assertEqual(rec["verdict"], "CONVERGED")
        self.assertEqual(runrecord.validate(rec), [])


class DashboardTest(unittest.TestCase):
    def test_render_drives_color_by_verdict(self):
        runs = [
            {"run_id": "W24", "verdict": "ESCALATE", "verifier_exit": 2,
             "eval": {"total": 4, "cutoff": 6, "max": 8}, "sources": []},
            {"run_id": "W25", "verdict": "CONVERGED", "verifier_exit": 0,
             "eval": {"total": 7, "cutoff": 6, "max": 8, "honesty_floor_met": True},
             "provenance_summary": {"recomputed": 6}, "sources": [{"path": "m.csv", "fresh": True}]},
            {"run_id": "W26", "verdict": "AWAITING_HUMAN", "verifier_exit": 0,
             "eval": {"total": 7, "cutoff": 6, "max": 8}, "sources": []},
        ]
        html = dashboard.render(runs, title="pm-metrics")
        self.assertIn("pill ok", html)        # CONVERGED green
        self.assertIn("pill bad", html)        # ESCALATE red
        self.assertIn("pill human", html)      # AWAITING_HUMAN
        self.assertIn("Human queue (1)", html)
        self.assertIn("6 recomputed", html)

    def test_load_and_empty(self):
        self.assertIn("no runs yet", dashboard.render([]))


class LearnTest(unittest.TestCase):
    def test_mines_recurring_verifier_failure(self):
        runs = [
            {"run_id": f"W{i}", "role_type": "pm-metrics",
             "verifier_findings": [{"check": "numeric_recompute",
                                    "code": "VALUE-MISS", "locus": "NPS"}],
             "eval": {"axes": {"causality": 1}}}
            for i in range(4)
        ]
        cands = learn.mine(runs, k=3)
        codes = {c["signature"] for c in cands}
        self.assertTrue(any("NPS" in c for c in codes))
        self.assertTrue(any(c["kind"] == "eval" for c in cands))  # causality<2 x4
        # below threshold yields nothing
        self.assertEqual(learn.mine(runs[:2], k=3), [])


class ScheduleTest(unittest.TestCase):
    def _runs(self, *pairs):  # (verdict, as_of)
        return [{"verdict": v, "sources": [{"path": "d.csv", "as_of": ao}]}
                for v, ao in pairs]

    def test_no_runs_should_run(self):
        run, _ = schedule.should_run([], "2026-06-28")
        self.assertTrue(run)

    def test_skip_when_converged_covers_window(self):
        runs = self._runs(("CONVERGED", "2026-06-21"))
        self.assertFalse(schedule.should_run(runs, "2026-06-21")[0])
        self.assertFalse(schedule.should_run(runs, "2026-06-14")[0])  # older
        self.assertTrue(schedule.should_run(runs, "2026-06-28")[0])   # newer window

    def test_non_converged_does_not_block_retry(self):
        runs = self._runs(("ESCALATE", "2026-06-28"))
        self.assertTrue(schedule.should_run(runs, "2026-06-28")[0])


class ShipTest(unittest.TestCase):
    """Bidirectional meta-verify of the ship gate: only a CONVERGED, still-passing,
    identity-bound deliverable produces a package; every other state blocks."""

    ART = ("# Weekly Update\n\n## Notes\nAll nominal.\n\n"
           "## Table\n| metric | value |\n| --- | --- |\n| DAU | 100 |\n")
    CFG = {"name": "t", "checks": ["schema"],
           "schema": {"required_headings": ["Table"],
                      "tables": [{"heading": "Table", "columns": 2, "min_rows": 1,
                                  "max_rows": 1, "label_col": 0,
                                  "required_labels": ["DAU"]}]}}

    def setUp(self):
        self.d = Path(tempfile.mkdtemp())
        self.art = self.d / "out.md"
        self.art.write_text(self.ART, encoding="utf-8")

    def _record(self, verdict="CONVERGED", **extra):
        rec = {"run_id": "W1", "role_type": "demo", "verifier_exit": 0,
               "verdict": verdict, "stop_class": "convergence",
               "eval": {"total": 8, "max": 8, "cutoff": 6, "honesty_floor_met": True},
               "sources": [{"path": "data/x.csv", "as_of": "2026-06-28"}],
               "timestamp": "2026-06-28T00:00:00"}
        rec.update(extra)
        return rec

    # — the gate blocks every non-shippable state —
    def test_blocks_awaiting_human(self):
        g = ship.gate(self._record("AWAITING_HUMAN"), self.ART, config=self.CFG,
                      base_dir=self.d)
        self.assertEqual(g["exit"], ship.BLOCKED_ESCALATE)
        self.assertFalse(g["shippable"])

    def test_blocks_capped_and_escalate(self):
        for v in ("CAPPED", "ESCALATE"):
            g = ship.gate(self._record(v), self.ART, config=self.CFG, base_dir=self.d)
            self.assertEqual(g["exit"], ship.BLOCKED_ESCALATE, v)

    def test_no_config_no_trust_escalates(self):
        g = ship.gate(self._record(), self.ART, config=None, trust_run=False)
        self.assertEqual(g["exit"], ship.BLOCKED_ESCALATE)
        self.assertIn("cannot re-verify", " ".join(g["reasons"]))

    def test_identity_mismatch_blocks(self):
        rec = self._record(output_sha256="deadbeef" * 8)
        g = ship.gate(rec, self.ART, config=self.CFG, base_dir=self.d)
        self.assertEqual(g["exit"], ship.BLOCKED_ESCALATE)
        self.assertEqual(g["identity"], "MISMATCH")

    def test_reverify_fixable_blocks_exit1(self):
        # A FIXABLE (exit-1) re-verify means the bytes drifted — block, don't ship.
        cfg = {"name": "t", "checks": ["schema"],
               "schema": {"required_headings": ["Table"],
                          "tables": self.CFG["schema"]["tables"],
                          "forbidden_patterns": [{"pattern": "nominal", "label": "x"}]}}
        g = ship.gate(self._record(), self.ART, config=cfg, base_dir=self.d)
        self.assertEqual(g["exit"], ship.BLOCKED_FIXABLE)
        self.assertFalse(g["shippable"])

    # — the gate ships only the fully-green state —
    def test_ships_converged_reverified(self):
        res = ship.ship(self.art, self._record(), config=self.CFG, base_dir=self.d,
                        now="2026-06-29", to="x@y.com")
        self.assertEqual(res["exit"], ship.SHIPPED)
        self.assertTrue(res["reverified"])
        kinds = {o["kind"] for o in res["outputs"]}
        self.assertEqual(kinds, {"html", "eml", "manifest"})
        for o in res["outputs"]:
            self.assertTrue(Path(o["path"]).exists())

    def test_identity_bind_passes(self):
        rec = self._record(output_sha256=ship._sha256_text(self.ART))
        g = ship.gate(rec, self.ART, config=self.CFG, base_dir=self.d)
        self.assertEqual(g["exit"], ship.SHIPPED)
        self.assertIn("bound", g["identity"])

    def test_trust_run_ships_without_reverify(self):
        res = ship.ship(self.art, self._record(), config=None, trust_run=True,
                        now="2026-06-29")
        self.assertEqual(res["exit"], ship.SHIPPED)
        self.assertFalse(res["reverified"])

    def test_blocked_writes_nothing(self):
        res = ship.ship(self.art, self._record("ESCALATE"), config=self.CFG,
                        base_dir=self.d)
        self.assertEqual(res["outputs"], [])
        self.assertFalse((self.d / "ship").exists())

    # — outputs: deterministic, valid, self-attesting —
    def test_html_has_provenance_cover_and_escapes(self):
        g = ship.gate(self._record(), self.ART, config=self.CFG, base_dir=self.d)
        doc = ship.render_html(self.ART + "\n<script>x</script>\n", record=self._record(),
                               gate_result=g, now="2026-06-29")
        self.assertIn("VERIFIED · CONVERGED", doc)
        self.assertIn("<table>", doc)
        self.assertIn("&lt;script&gt;", doc)       # injection escaped
        self.assertNotIn("<script>x", doc)

    def test_html_neutralizes_unsafe_link_schemes(self):
        # Connector-derived markdown can carry javascript:/data: links, and the
        # shipped HTML is opened/forwarded by humans — unsafe schemes must not
        # become hrefs (H1). Safe http/mailto/relative links still render.
        body = ("[click me](javascript:alert(document.cookie))\n\n"
                "[evil](data:text/html,<b>x</b>)\n\n"
                "[docs](https://example.com/x)\n\n"
                "[mail](mailto:a@b.com)\n\n[src](data/m.csv#L1)\n")
        doc = ship.render_html(body, record=self._record(),
                               gate_result=ship.gate(self._record(), self.ART,
                                                      config=self.CFG, base_dir=self.d),
                               now="2026-06-29")
        self.assertNotIn("javascript:", doc)              # scheme dropped entirely
        self.assertNotIn('href="data:', doc)
        self.assertIn("click me", doc)                    # link text preserved
        self.assertIn('href="https://example.com/x"', doc)
        self.assertIn('href="mailto:a@b.com"', doc)
        self.assertIn('href="data/m.csv#L1"', doc)        # relative link survives

    def test_eml_valid_and_deterministic(self):
        a = ship.build_eml("<p>hi</p>", subject="S", to="a@b.com", run_id="W1",
                           seed="abc123", now="2026-06-29")
        b = ship.build_eml("<p>hi</p>", subject="S", to="a@b.com", run_id="W1",
                           seed="abc123", now="2026-06-29")
        self.assertEqual(a, b)                      # byte-identical (determinism)
        m = email.message_from_bytes(a)
        self.assertEqual(m["To"], "a@b.com")
        types = [p.get_content_type() for p in m.walk()]
        self.assertIn("text/html", types)
        self.assertIn("text/plain", types)

    def test_eml_attaches_pdf(self):
        pdf = self.d / "x.pdf"
        pdf.write_bytes(b"%PDF-1.4\n%%EOF\n")
        m = email.message_from_bytes(
            ship.build_eml("<p>hi</p>", subject="S", seed="s", pdf_path=str(pdf)))
        self.assertEqual(m.get_content_type(), "multipart/mixed")
        self.assertTrue(any(p.get_content_type() == "application/pdf" for p in m.walk()))


if __name__ == "__main__":
    unittest.main(verbosity=2)
