# SPDX-FileCopyrightText: Copyright The Zephyr Project Contributors
# SPDX-License-Identifier: Apache-2.0

"""Regression tests for the deliberately small SSA subset."""

import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from analyze_artifacts import analyze

PRODUCER = """\
;; Function make_value (make_value)
struct pair make_value ()
{
  struct pair out;
  <bb 2> :
  [/root/src/value.c:101:2] out.first = 2;
  _1 = out.first;
  _2 = _1 + 5;
  [/root/src/value.c:107:2] out.second = _2;
  <retval> = out;
  return <retval>;
}
"""
TEST = """\
;; Function pair_test_value (pair_test_value)
void pair_test_value ()
{
  struct pair actual;
  <bb 2> :
  [/root/src/test_value.c:20:2] # .MEM_2 = VDEF <.MEM_1(D)>
  actual = make_value (9); [return slot optimization]
  _1 = actual.{field};
  _2 = _1 == 7;
  _msg_3 = 0;
  if (_msg_3 != 0)
    goto <bb 3>; [INV]
  else
    goto <bb 4>; [INV]
  <bb 3> :
  iftmp.0_4 = "message";
  goto <bb 5>; [INV]
  <bb 4> :
  iftmp.0_5 = "";
  <bb 5> :
  # iftmp.0_6 = PHI <iftmp.0_4(3), iftmp.0_5(4)>
  [/root/src/test_value.c:24:2] _ret_7 = z_zassert (_2, iftmp.0_6);
  return;
}
"""
TAG = "pair.test_value"


class TestAnalysis(unittest.TestCase):
    def check(self, field="first", *, callee=PRODUCER, test=None, omit=(), lines=(101, 107)):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            sources = {}
            for name, ssa, lines in (
                ("value.c", callee, lines),
                ("test_value.c", test or TEST.replace("{field}", field), (20, 24)),
            ):
                dump = root / (name + ".ssa")
                dump.write_text(ssa)
                sources["src/" + name] = {
                    "ssa": dump.name,
                    "tests": {TAG: [
                        {"line_number": line, "count": 1} for line in lines if line not in omit
                    ]},
                }
            manifest = root / "artifacts.json"
            manifest.write_text(json.dumps({
                "board": "mps2/an385",
                "gcc_version": "14.3.0",
                "sources": sources,
                "tests": {TAG: "sample.pair.value"},
            }))
            return analyze(manifest)[TAG]

    def test_only_the_observed_field_is_checked(self):
        first, second = self.check()["statements"]
        self.assertEqual(first["classification"], "checked")
        self.assertEqual(second["classification"], "executed but unchecked")
        self.assertEqual(second["count"], 1)

    def test_a_field_read_follows_preceding_store_and_call(self):
        first, second = self.check("second")["statements"]
        self.assertEqual(first["classification"], "checked")
        self.assertEqual(second["classification"], "checked")
        chain, = first["assertions"]
        self.assertTrue(any("make_value (9)" in step["ssa"] for step in chain))
        self.assertEqual(chain[-1]["line"], 101)

    def test_missing_counter_is_unknown(self):
        self.assertEqual(self.check(omit=(107,))["statements"][1]["classification"], "unknown")

    def test_missing_assertion_counter_prevents_an_unchecked_claim(self):
        self.assertEqual(self.check(omit=(24,))["classification"], "unknown")

    def test_pointer_store_is_not_ignored(self):
        callee = PRODUCER.replace("out.second = _2", "pointer_3->second = _2")
        self.assertEqual(self.check(callee=callee)["classification"], "unknown")

    def test_path_that_bypasses_assertion_is_not_inferred_from_line_count(self):
        test = TEST.replace("{field}", "first").replace('iftmp.0_5 = "";', "return;")
        self.assertEqual(self.check(test=test)["classification"], "unknown")

    def test_second_producer_call_is_unknown(self):
        call = "actual = make_value (9); [return slot optimization]"
        test = TEST.replace("{field}", "first").replace(call, f"{call}\n  {call}")
        self.assertEqual(self.check(test=test)["classification"], "unknown")

    def test_struct_copy_in_test_is_unknown(self):
        test = TEST.replace("_1 = actual.{field};", "copy = actual;\n  _1 = copy.first;")
        self.assertEqual(self.check(test=test)["classification"], "unknown")

    def test_struct_passed_to_helper_is_unknown(self):
        test = TEST.replace("_1 = actual.{field};", "check_pair (&actual);\n  _1 = actual.first;")
        self.assertEqual(self.check(test=test)["classification"], "unknown")

    def test_expectation_is_not_treated_as_assertion(self):
        test = TEST.replace("{field}", "first").replace("z_zassert", "z_zexpect")
        result = self.check(test=test)
        self.assertEqual(result["classification"], "unknown")
        self.assertEqual(result["reason"], "unsupported call: z_zexpect")

    def test_overwritten_store_is_unchecked(self):
        callee = PRODUCER.replace(
            "out.first = 2;", "out.first = 2;\n  [/root/src/value.c:103:2] out.first = 3;"
        )
        rows = self.check(callee=callee, lines=(101, 103, 107))["statements"]
        self.assertEqual(
            [(row["line"], row["classification"]) for row in rows],
            [(101, "executed but unchecked"), (103, "checked"), (107, "executed but unchecked")],
        )

    def test_self_comparison_counts_as_checked(self):
        # Known limit: dependency is not oracle strength. x == x still depends on x.
        test = TEST.replace("{field}", "second").replace("_2 = _1 == 7;", "_2 = _1 == _1;")
        rows = self.check(test=test)["statements"]
        self.assertEqual(rows[1]["classification"], "checked")

    def test_same_artifacts_give_identical_results(self):
        self.assertEqual(self.check(), self.check())


if __name__ == "__main__":
    unittest.main()
