"""A high statement count cannot conceal missing critical branch evidence."""

import unittest

from scripts.check_coverage import check


def report(covered=9, total=10):
    return {
        "files": {
            "site-packages/ambient_cell/domain/policy.py": {
                "summary": {"num_branches": total, "covered_branches": covered}
            },
            "site-packages/ambient_cell/platform/job_execution/worker.py": {
                "summary": {"num_branches": total, "covered_branches": covered}
            },
        }
    }


class CoverageTests(unittest.TestCase):
    def test_passing_critical_branch_inventory(self):
        self.assertEqual(check(report()), 90)

    def test_missing_worker_cannot_be_hidden_by_domain(self):
        value = report()
        del value["files"]["site-packages/ambient_cell/platform/job_execution/worker.py"]
        with self.assertRaisesRegex(ValueError, "omits"):
            check(value)

    def test_low_branches_fail_independently_of_statement_coverage(self):
        with self.assertRaisesRegex(ValueError, "below"):
            check(report(covered=1))

    def test_empty_branch_inventory_fails(self):
        with self.assertRaisesRegex(ValueError, "inventory"):
            check(report(covered=0, total=0))

    def test_boolean_or_nonfinite_counts_do_not_establish_evidence(self):
        for value in [True, float("nan")]:
            with self.subTest(value=value), self.assertRaises(ValueError):
                check(report(covered=value))
