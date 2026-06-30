"""Self-tests for the verifier engine — exercises all six checks + the formula
evaluator with tiny temp fixtures. This is the engine's own meta-verification:
known-good must be OK, known-bad must be FIXABLE or ESCALATE.

Run:  PYTHONPATH=.. python3 -m unittest -v
  or: PYTHONPATH=.. python3 test_engine.py
"""

import tempfile
import unittest
from pathlib import Path

from harness_verify.checks import (citation, coverage, freshness, membership,
                                   numeric, numeric_closure, schema)
from harness_verify.checks.base import ESCALATE, FIXABLE, OK, clip
from harness_verify.formula import FormulaError, evaluate
from harness_verify.sources import SourceError, resolve_source


def _write(d: Path, name: str, text: str) -> Path:
    p = d / name
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text, encoding="utf-8")
    return p


CSV = ("week,promoters,detractors,responses,visits,signups\n"
       "W1,580,190,1100,9900,1290\n"
       "W2,600,240,1150,9600,1180\n")


class FormulaTest(unittest.TestCase):
    def test_arithmetic(self):
        v = evaluate("(p - d) / r * 100", {"p": 600, "d": 240, "r": 1150})
        self.assertAlmostEqual(v, 31.3043, places=3)

    def test_rejects_calls_and_unknowns(self):
        with self.assertRaises(FormulaError):
            evaluate("__import__('os').system('x')", {})
        with self.assertRaises(FormulaError):
            evaluate("nope + 1", {"yes": 1})

    def test_overflow_is_formula_error_not_crash(self):
        # a runaway ** must ESCALATE as a FormulaError, not raise OverflowError
        # out of the engine (M1). numeric.run only catches FormulaError.
        with self.assertRaises(FormulaError):
            evaluate("a ** a ** 6", {"a": 99})
        with self.assertRaises(FormulaError):
            evaluate("(-a) ** 0.5", {"a": 2})   # non-real result, not a metric


class NumericTest(unittest.TestCase):
    def setUp(self):
        self.d = Path(tempfile.mkdtemp())
        _write(self.d, "data/m.csv", CSV)
        self.cfg = {
            "source": "data/m.csv", "key_column": "week",
            "current": "W2", "previous": "W1",
            "claim_table": {"heading": "Verification Table"},
            "metrics": [
                {"label": "NPS",
                 "formula": "(promoters - detractors) / responses * 100",
                 "kind": "points", "wow": "abs"},
            ],
        }

    def _out(self, nps_val, nps_wow, prose):
        return (f"# r\n\n{prose}\n\n## Verification Table\n"
                f"| metric | now | WoW |\n| --- | --- | --- |\n"
                f"| NPS | {nps_val} | {nps_wow} |\n")

    def test_good(self):
        r = numeric.run(self.cfg, self._out("31.3", "-4.2", "NPS 하락."), self.d)
        self.assertEqual(r.severity(), OK)
        self.assertEqual(r.recomputed, 1)

    def test_value_miss(self):
        r = numeric.run(self.cfg, self._out("31.3", "+2.0", "NPS flat."), self.d)
        self.assertEqual(r.severity(), FIXABLE)
        self.assertTrue(any(f.code == "VALUE-MISS" for f in r.findings))

    def test_direction_conflict(self):
        r = numeric.run(self.cfg, self._out("31.3", "-4.2", "NPS 상승세."), self.d)
        self.assertTrue(any(f.code == "DIRECTION-CONFLICT" for f in r.findings))

    def test_missing_table_escalates(self):
        r = numeric.run(self.cfg, "# r\n\nno table here\n", self.d)
        self.assertEqual(r.severity(), ESCALATE)

    def test_overflow_formula_escalates_not_crash(self):
        # a runaway ** in a config formula must ESCALATE (FORMULA-ERROR), not
        # crash the verifier with an OverflowError (M1).
        cfg = dict(self.cfg, metrics=[
            {"label": "NPS", "formula": "promoters ** promoters ** responses",
             "kind": "points", "wow": "abs"}])
        r = numeric.run(cfg, self._out("1", "1", "x"), self.d)
        self.assertEqual(r.severity(), ESCALATE)
        self.assertTrue(any(f.code == "FORMULA-ERROR" for f in r.findings))


class SchemaTest(unittest.TestCase):
    def test_cardinality_escalates(self):
        d = Path(tempfile.mkdtemp())
        cfg = {"tables": [{"heading": "T", "min_rows": 6, "max_rows": 6}]}
        out = "## T\n| a | b |\n| --- | --- |\n| x | 1 |\n| y | 2 |\n"
        r = schema.run(cfg, out, d)
        self.assertEqual(r.severity(), ESCALATE)
        self.assertTrue(any(f.code == "ROW-CARDINALITY" for f in r.findings))


class CoverageTest(unittest.TestCase):
    def setUp(self):
        self.d = Path(tempfile.mkdtemp())
        _write(self.d, "issues.csv",
               "id,status,priority\nJ-1,Open,High\nJ-2,Done,High\nJ-3,Open,Low\n")
        self.cfg = {"source": "issues.csv", "key_field": "id",
                    "filters": [{"field": "status", "op": "!=", "value": "Done"},
                                {"field": "priority", "op": "==", "value": "High"}]}

    def test_uncovered_is_fixable(self):
        # required set = {J-1}; output omits it
        r = coverage.run(self.cfg, "report mentions nothing relevant", self.d)
        self.assertEqual(r.severity(), FIXABLE)
        self.assertTrue(any(f.locus == "J-1" for f in r.findings))

    def test_covered_is_ok(self):
        r = coverage.run(self.cfg, "we addressed J-1 this week", self.d)
        self.assertEqual(r.severity(), OK)

    def test_missing_field_escalates(self):
        cfg = dict(self.cfg, filters=[{"field": "nope", "op": "==", "value": "x"}])
        r = coverage.run(cfg, "anything", self.d)
        self.assertEqual(r.severity(), ESCALATE)


class CitationTest(unittest.TestCase):
    def setUp(self):
        self.d = Path(tempfile.mkdtemp())
        _write(self.d, "src/notes.md",
               "line one\nThe customer asked for SSO support repeatedly.\nline three\n")
        self.cfg = {"snapshots": ["src/notes.md"], "min_verbatim": 10}

    def test_good_span_ok(self):
        out = "Users want SSO support repeatedly. [src: src/notes.md#L2-L2]\n"
        r = citation.run(self.cfg, out, self.d)
        self.assertEqual(r.severity(), OK)

    def test_dead_anchor_escalates(self):
        out = "Claim. [src: ghost.md#L1-L1]\n"
        r = citation.run(self.cfg, out, self.d)
        self.assertEqual(r.severity(), ESCALATE)
        self.assertTrue(any(f.code == "DEAD-ANCHOR" for f in r.findings))

    def test_unanchored_fact_fixable(self):
        out = "Revenue grew to 42 million dollars.\n"
        r = citation.run(self.cfg, out, self.d)
        self.assertTrue(any(f.code == "UNANCHORED" for f in r.findings))


class MembershipTest(unittest.TestCase):
    def test_def_version_mismatch_escalates(self):
        d = Path(tempfile.mkdtemp())
        _write(d, "defs.json", '{"win_rate_window_days": 90}')
        cfg = {"definition_version": {"defs_file": "defs.json",
                                      "expected_sha256": "deadbeef", "version": "v1"}}
        r = membership.run(cfg, "", d)
        self.assertEqual(r.severity(), ESCALATE)

    def test_oov_escalates(self):
        d = Path(tempfile.mkdtemp())
        cfg = {"vocabularies": [{"heading": "Pipeline", "col": 1,
                                 "allowed": ["Open", "Won", "Lost"]}]}
        out = "## Pipeline\n| deal | stage |\n| --- | --- |\n| A | Negotiating |\n"
        r = membership.run(cfg, out, d)
        self.assertEqual(r.severity(), ESCALATE)

    def test_disclosed_definition_tamper_escalates(self):
        # file hash intact, but the report discloses a weight != the signed one
        d = Path(tempfile.mkdtemp())
        _write(d, "defs.json", '{"stage_weights": {"Proposal": 0.5, "Negotiation": 0.75}}')
        cfg = {"disclosed_definitions": [
            {"defs_file": "defs.json", "mapping": "stage_weights", "tolerance": 0.001}]}
        out = "Basis: Proposal 0.50 / Negotiation 0.90.\n"
        r = membership.run(cfg, out, d)
        self.assertEqual(r.severity(), ESCALATE)
        self.assertTrue(any(f.code == "DEF-VALUE-TAMPER" for f in r.findings))

    def test_disclosed_definition_faithful_ok(self):
        d = Path(tempfile.mkdtemp())
        _write(d, "defs.json", '{"stage_weights": {"Proposal": 0.5, "Negotiation": 0.75}}')
        cfg = {"disclosed_definitions": [
            {"defs_file": "defs.json", "mapping": "stage_weights", "tolerance": 0.001}]}
        out = "Basis: Proposal 0.50 / Negotiation 0.75.\nNegotiation deal looks strong.\n"
        r = membership.run(cfg, out, d)
        self.assertEqual(r.severity(), OK)


class FreshnessTest(unittest.TestCase):
    def setUp(self):
        self.d = Path(tempfile.mkdtemp())
        _write(self.d, "a.csv", "k,v\n1,x\n2,y\n")
        _write(self.d, "b.csv", "k,w\n1,p\n2,q\n")

    def test_stale_escalates(self):
        cfg = {"sources": [{"path": "a.csv", "as_of": "2026-01-01",
                            "freshness_max_age_days": 7}]}
        r = freshness.run(cfg, "", self.d, now="2026-06-28")
        self.assertEqual(r.severity(), ESCALATE)
        self.assertTrue(any(f.code == "STALE" for f in r.findings))

    def test_fresh_ok(self):
        cfg = {"sources": [{"path": "a.csv", "as_of": "2026-06-25",
                            "freshness_max_age_days": 7}]}
        r = freshness.run(cfg, "", self.d, now="2026-06-28")
        self.assertEqual(r.severity(), OK)

    def test_join_ok_and_unmatched(self):
        ok = freshness.run({"joins": [{"left": "a.csv", "right": "b.csv", "key": "k"}]},
                           "", self.d)
        self.assertEqual(ok.severity(), OK)
        _write(self.d, "b.csv", "k,w\n1,p\n3,r\n")  # key 3 unmatched, 2 missing
        bad = freshness.run({"joins": [{"left": "a.csv", "right": "b.csv", "key": "k"}]},
                            "", self.d)
        self.assertEqual(bad.severity(), ESCALATE)


class RegressionTest(unittest.TestCase):
    """Covers the code-review fixes (review pass before Phase 3)."""

    def setUp(self):
        self.d = Path(tempfile.mkdtemp())

    # #1 zero baseline → ESCALATE, not ZeroDivisionError
    def test_numeric_zero_baseline_escalates(self):
        _write(self.d, "m.csv", "week,a\nW1,0\nW2,50\n")
        cfg = {"source": "m.csv", "key_column": "week", "current": "W2",
               "previous": "W1", "claim_table": {"heading": "VT"},
               "metrics": [{"label": "A", "formula": "a", "kind": "count", "wow": "pct"}]}
        out = "# r\n## VT\n| m | v | w |\n| - | - | - |\n| A | 50 | 0 |\n"
        r = numeric.run(cfg, out, self.d)
        self.assertEqual(r.severity(), ESCALATE)
        self.assertTrue(any(f.code == "ZERO-BASELINE" for f in r.findings))

    # #3 direction screen uses word boundaries for ASCII words
    def _dir_cfg(self):
        _write(self.d, "m.csv", "week,a\nW1,100\nW2,50\n")
        return {"source": "m.csv", "key_column": "week", "current": "W2",
                "previous": "W1", "claim_table": {"heading": "VT"},
                "metrics": [{"label": "X", "formula": "a", "kind": "count", "wow": "abs"}]}

    def _dir_out(self, prose):
        return f"# r\n{prose}\n## VT\n| m | v | w |\n| - | - | - |\n| X | 50 | -50 |\n"

    def test_direction_no_false_positive_substring(self):
        # "support" contains "up" but must NOT trigger a positive direction
        r = numeric.run(self._dir_cfg(), self._dir_out("X has great support."), self.d)
        self.assertFalse(any(f.code == "DIRECTION-CONFLICT" for f in r.findings))

    def test_direction_true_conflict_still_flags(self):
        r = numeric.run(self._dir_cfg(), self._dir_out("X rose sharply."), self.d)
        self.assertTrue(any(f.code == "DIRECTION-CONFLICT" for f in r.findings))

    # #4 coverage numeric op on non-numeric cell → ESCALATE, not ValueError
    def test_coverage_nonnumeric_escalates(self):
        _write(self.d, "i.csv", "id,arr\nA,100\nB,N/A\n")
        cfg = {"source": "i.csv", "key_field": "id",
               "filters": [{"field": "arr", "op": ">", "value": 50}]}
        r = coverage.run(cfg, "anything", self.d)
        self.assertEqual(r.severity(), ESCALATE)
        self.assertTrue(any(f.code == "NON-NUMERIC" for f in r.findings))

    # #8 magnitude suffix parsing
    def test_to_number_magnitude(self):
        from harness_verify.sources import to_number
        self.assertEqual(to_number("$1.2M"), 1_200_000)
        self.assertEqual(to_number("3.4k"), 3_400)
        self.assertEqual(to_number("$92,100"), 92_100)
        self.assertAlmostEqual(to_number("-0.7%p"), -0.7)

    # #9 bad cell_patterns → ESCALATE, not crash
    def test_schema_bad_cell_pattern_escalates(self):
        cfg = {"tables": [{"heading": "T", "cell_patterns": {"1": "[unclosed"}}]}
        out = "## T\n| a | b |\n| - | - |\n| x | 1 |\n"
        r = schema.run(cfg, out, self.d)
        self.assertTrue(any(f.code == "BAD-CELL-PATTERN" for f in r.findings))

    # #10 table spec without heading does not crash the audit
    def test_schema_no_heading_no_crash(self):
        cfg = {"tables": [{"columns": 2}]}
        out = "## anything\n| a | b |\n| - | - |\n| x | 1 |\n"
        r = schema.run(cfg, out, self.d)  # must not raise
        self.assertEqual(r.severity(), OK)

    # #11 multi-group anchor_pattern must not crash
    def test_citation_multigroup_pattern_no_crash(self):
        _write(self.d, "s.md", "the SSO request\n")
        cfg = {"snapshots": ["s.md"], "anchor_pattern": r"\[(src):\s*([^\]]+)\]"}
        out = "claim [src: s.md#L1-L1]\n"
        citation.run(cfg, out, self.d)  # must not raise AttributeError

    # #5 loadbearing default no longer flags ordinary capitalized words
    def test_citation_plain_sentence_not_unanchored(self):
        cfg = {"snapshots": []}
        r = citation.run(cfg, "The team shipped the feature.\n", self.d)
        self.assertFalse(any(f.code == "UNANCHORED" for f in r.findings))

    # #7 join cardinality
    def test_join_unknown_cardinality_escalates(self):
        _write(self.d, "a.csv", "k\n1\n")
        _write(self.d, "b.csv", "k\n1\n")
        cfg = {"joins": [{"left": "a.csv", "right": "b.csv", "key": "k",
                          "cardinality": "weird"}]}
        r = freshness.run(cfg, "", self.d)
        self.assertTrue(any(f.code == "JOIN-CARDINALITY" for f in r.findings))

    def test_join_1N_unmatched_escalates(self):
        _write(self.d, "a.csv", "k\n1\n")          # parent
        _write(self.d, "b.csv", "k\n1\n2\n")        # child key 2 has no parent
        cfg = {"joins": [{"left": "a.csv", "right": "b.csv", "key": "k",
                          "cardinality": "1:N"}]}
        r = freshness.run(cfg, "", self.d)
        self.assertTrue(any(f.code == "JOIN-UNMATCHED" for f in r.findings))

    # #12 vocabulary without col → clear ESCALATE, not spurious OOV
    def test_membership_missing_col_escalates(self):
        cfg = {"vocabularies": [{"allowed": ["green", "red"]}]}
        out = "## T\n| metric | status |\n| - | - |\n| Activation | green |\n"
        r = membership.run(cfg, out, self.d)
        self.assertTrue(any(f.code == "VOCAB-COL-MISSING" for f in r.findings))

    # #15 a dashes-only DATA row after the separator is kept, not a reset
    def test_table_dashes_data_row_kept(self):
        from harness_verify.sources import parse_markdown_table
        out = "## T\n| a | b |\n| --- | --- |\n| x | 1 |\n| --- | 2 |\n"
        rows = parse_markdown_table(out, "T")
        self.assertEqual(len(rows), 2)  # both data rows kept (header dropped once)

    # Phase 3: freshness reads sources from a sources.json manifest
    def test_freshness_manifest_stale_escalates(self):
        _write(self.d, "data/x.csv", "k,v\n1,a\n")
        _write(self.d, "sources.json",
               '{"sources": [{"path": "data/x.csv", "as_of": "2026-01-01", '
               '"freshness_max_age_days": 7}]}')
        r = freshness.run({"manifest": "sources.json"}, "", self.d, now="2026-06-28")
        self.assertEqual(r.severity(), ESCALATE)
        self.assertTrue(any(f.code == "STALE" for f in r.findings))

    def test_freshness_bad_manifest_escalates(self):
        r = freshness.run({"manifest": "nope.json"}, "", self.d)
        self.assertTrue(any(f.code == "MANIFEST-ERROR" for f in r.findings))

    # document-level format rules (surfaced by the LinkedIn dogfood): a forbidden
    # pattern (AI-slop) is FIXABLE; a missing required structure is FIXABLE.
    def test_schema_forbidden_pattern_fixable(self):
        cfg = {"forbidden_patterns": [{"pattern": "[—–]", "label": "em-dash"}]}
        r = schema.run(cfg, "a clean line.\nthis one has — a dash.\n", self.d)
        self.assertEqual(r.severity(), FIXABLE)
        self.assertTrue(any(f.code == "FORBIDDEN" for f in r.findings))

    def test_schema_required_pattern_fixable(self):
        cfg = {"required_patterns": [{"pattern": r"^\s*\d+\.\s", "label": "numbered", "min_count": 3}]}
        r = schema.run(cfg, "1. one\n2. two\nno third number\n", self.d)
        self.assertEqual(r.severity(), FIXABLE)
        self.assertTrue(any(f.code == "MISSING-REQUIRED" for f in r.findings))

    def test_schema_patterns_clean_ok(self):
        cfg = {"forbidden_patterns": [{"pattern": "[—–]", "label": "em-dash"}],
               "required_patterns": [{"pattern": r"^\s*\d+\.\s", "label": "numbered", "min_count": 2}]}
        r = schema.run(cfg, "1. one\n2. two\n3. three\n", self.d)
        self.assertEqual(r.severity(), OK)


class NumericClosureTest(unittest.TestCase):
    """⑦ derived-view numeric closure — figures in a declared derived section
    must reconcile to a verified table cell / column sum / allowed constant."""

    def setUp(self):
        self.d = Path(tempfile.mkdtemp())
        self.table = ("## Pipeline\n| Stage | Weighted |\n| --- | --- |\n"
                      "| A | $2,000 |\n| B | $10,000 |\n| C | $150,000 |\n")
        self.cfg = {"sections": ["board view"],
                    "allowed_tables": [{"heading": "Pipeline"}],
                    "allow_column_sums": True}

    def _out(self, board):
        return f"# r\n\n{self.table}\n## board view\n{board}\n"

    def test_fabricated_orphan_is_fixable(self):
        out = self._out("Forecast lands at $372,000 against $600,000 quota → 62% coverage.")
        r = numeric_closure.run(self.cfg, out, self.d)
        self.assertEqual(r.severity(), FIXABLE)
        self.assertTrue(any(f.code == "UNRECONCILED-FIGURE" for f in r.findings))

    def test_restatement_of_table_cell_is_ok(self):
        r = numeric_closure.run(self.cfg, self._out("The largest deal is $150,000."), self.d)
        self.assertEqual(r.severity(), OK)

    def test_column_sum_is_allowed(self):
        # $162,000 = sum of the Weighted column; allowed only with allow_column_sums
        r = numeric_closure.run(self.cfg, self._out("Total weighted pipeline is $162,000."), self.d)
        self.assertEqual(r.severity(), OK)

    def test_absent_section_never_trips(self):
        out = f"# r\n\n{self.table}\n## Actions\n- ship it for $999,999.\n"
        r = numeric_closure.run(self.cfg, out, self.d)
        self.assertEqual(r.severity(), OK)  # no declared derived section present

    def test_bare_integers_ignored(self):
        # slide numbers / ordinals are not figures → no false positive
        r = numeric_closure.run(self.cfg, self._out("See slide 3; the top 2 deals matter."), self.d)
        self.assertEqual(r.severity(), OK)


class PathContainmentTest(unittest.TestCase):
    """A config / manifest from an untrusted harness folder must not read files
    *outside* the harness root via an absolute path or ``..`` (H2). The resolver
    refuses to escape, and each loader turns the escape into an ESCALATE finding
    rather than disclosing the file's contents."""

    def setUp(self):
        self.d = Path(tempfile.mkdtemp())
        # a "secret" snapshot living OUTSIDE the harness root, in its own temp dir
        outside_dir = Path(tempfile.mkdtemp())
        self.secret = outside_dir / "secret.csv"
        self.secret.write_text(
            "week,promoters,detractors,responses\nW1,1,1,1\n", encoding="utf-8")

    # — the resolver itself —
    def test_resolver_rejects_absolute_and_dotdot(self):
        with self.assertRaises(SourceError):
            resolve_source(self.d, str(self.secret))          # absolute escape
        with self.assertRaises(SourceError):
            resolve_source(self.d, "../../../../etc/passwd")  # traversal escape
        # a legitimate in-root relative path resolves fine
        inside = resolve_source(self.d, "data/m.csv")
        self.assertTrue(str(inside).startswith(str(self.d.resolve())))

    # — every loader site converts an escape into ESCALATE, never a read —
    def test_coverage_escape_escalates(self):
        r = coverage.run({"source": str(self.secret), "key_field": "week"},
                         "anything", self.d)
        self.assertEqual(r.severity(), ESCALATE)
        self.assertTrue(any("escapes the harness root" in f.message for f in r.findings))

    def test_numeric_escape_escalates(self):
        r = numeric.run({"source": str(self.secret), "key_column": "week",
                         "current": "W1", "previous": "W1"}, "# r\n", self.d)
        self.assertEqual(r.severity(), ESCALATE)

    def test_freshness_source_escape_escalates(self):
        r = freshness.run(
            {"sources": [{"path": str(self.secret), "as_of": "2026-06-28"}]},
            "# r\n", self.d)
        self.assertEqual(r.severity(), ESCALATE)
        self.assertTrue(any("escapes the harness root" in f.message for f in r.findings))

    def test_membership_defs_escape_escalates(self):
        r = membership.run({"definition_version": {"defs_file": str(self.secret)}},
                           "# r\n", self.d)
        self.assertEqual(r.severity(), ESCALATE)
        self.assertTrue(any("escapes the harness root" in f.message for f in r.findings))

    def test_citation_snapshot_escape_escalates(self):
        # a malicious snapshots allowlist pointing at an out-of-root file, cited by
        # the deliverable, must not be read — the resolver refuses the escape.
        cfg = {"snapshots": ["../secret.csv"], "min_verbatim": 4,
               "require_anchor_if": r"\bclaim\b"}
        out = "# r\n\nA claim. [src: ../secret.csv#L1-L2]\n"
        r = citation.run(cfg, out, self.d)
        self.assertEqual(r.severity(), ESCALATE)
        self.assertTrue(any("escapes the harness root" in f.message for f in r.findings))


class RedactionTest(unittest.TestCase):
    """Findings cap source-derived values so a row/body can't dump unbounded
    (possibly personal) content into the persisted run record / dashboard (F3)."""

    def test_clip_keeps_short_caps_long(self):
        self.assertEqual(clip("Done"), "'Done'")
        long = clip("z" * 500)
        self.assertLessEqual(len(long), 50)
        self.assertTrue(long.endswith("…"))

    def test_membership_oov_does_not_dump_full_value(self):
        d = Path(tempfile.mkdtemp())
        secret = "John Q. Public <john@example.com> " + "z" * 300
        cfg = {"vocabularies": [{"allowed": ["Open", "Done"], "col": 1,
                                 "heading": "Items"}]}
        out = f"## Items\n| id | status |\n| --- | --- |\n| A | {secret} |\n"
        r = membership.run(cfg, out, d)
        self.assertEqual(r.severity(), ESCALATE)
        self.assertTrue(any(f.code == "OOV" for f in r.findings))
        # neither the message nor the locus carries the unbounded body
        for f in r.findings:
            self.assertNotIn("z" * 300, f.message)
            self.assertNotIn("z" * 300, f.locus)


if __name__ == "__main__":
    unittest.main(verbosity=2)
