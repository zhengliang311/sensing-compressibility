"""Only the new fixed-suffix selection, with a synthetic ledger."""
from unittest import TestCase
from unittest.mock import patch

from scripts.revision import submit_stage2_epa_placement_fault_wave_once_20261213_r1 as ctl
from scripts.revision.test_stage2_epa_placement_fault_remainder_20261214_r1 import history, plan


def reviewed(path):
    if "remainder" not in path:
        raise ValueError("wrong release record")
    name = ("submit_stage2_epa_placement_fault_wave_once_20261213_r1.py"
            if "_entry_" in path else "stage2_epa_placement_fault_remainder_20261214_r1.py")
    if path.endswith("_tests.json"):
        return dict(main="PASS", python_exit=0, files=["scripts/revision/"+name])
    return dict(independent="PASS", module="scripts/revision/"+name)


class SuffixEntry(TestCase):
    @patch.object(ctl, "read", side_effect=reviewed)
    def test_exact_first_slot_until_claim_and_no_cross_batch(self, _):
        with history() as (_records, claim, _accept, _bound):
            batches = plan.remainder(plan.CASE, parallel_slots=5)["batches"]
            first, second = batches[0][:2]
            req, audit = ctl.score_request(plan.CASE, *first, 120, 1)
            self.assertEqual([req[k] for k in ("budget","start","stop")], first)
            self.assertEqual((audit["batch_number"], audit["batches"]), (1, batches))
            self.assertNotIn("requests", audit)
            for part in (second, batches[1][0], [first[0], first[1], first[2]-1]):
                with self.assertRaises(ValueError):
                    ctl.score_request(plan.CASE, *part, 120, 1)
            claim(*first)
            with self.assertRaises(ValueError):
                ctl.score_request(plan.CASE, *first, 120, 1)
            self.assertEqual(ctl.score_request(plan.CASE, *second, 120, 1)[0]["stop"], second[2])

    def test_cannot_borrow_earlier_reviews(self):
        def pending(path):
            record = reviewed(path)
            if "_entry_" in path and "independent" in record:
                record["independent"] = "PENDING"
            return record
        with patch.object(ctl, "read", side_effect=pending), self.assertRaisesRegex(RuntimeError, "review"):
            ctl.score_request(plan.CASE, 53, 340, 460, 120, 5)
