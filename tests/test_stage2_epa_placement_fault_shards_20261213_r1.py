import unittest
from unittest.mock import patch

from scripts.revision import stage2_epa_placement_fault_shards_20261213_r1 as shards
from tests.test_stage2_epa_placement_fault_pilots_20261213_r1 import example


def fixture():
    # One pilot owner, two new failed sets and a repeat of A under another draw.
    data = example()
    a = dict(data.pop("direct")[0], source="new", original_budget=2)
    b = dict(a, owner_key="B", failed_rows=[1], survivors=[0])
    owners = dict(old=dict(source="placement_pilot"), A=a, B=b)
    data.pop("references")
    data.pop("pairs")
    data["cfg"]["N"] = 3
    mapping = dict(case="L1__full_training", method="sample_lmmse", views=list(shards.VIEWS),
                   future_read=False, owners=owners, new_by_budget={"2":["A","B"], "3":[]},
                   ledger=[dict(control_fault_owner=k) for k in ("old","A","A","B")])
    return mapping, data


class NewOwnerTests(unittest.TestCase):
    def test_no_split_overlap_or_pilot_replay(self):
        m, _ = fixture()
        parts = shards.partition(m, {"2":1})
        self.assertEqual([p["keys"] for p in parts], [["A"],["B"]])
        self.assertEqual([p["start"] for p in parts], [0,1])
        m["new_by_budget"]["2"] = ["A"]
        with self.assertRaisesRegex(ValueError, "missing"):
            shards.partition(m, {"2":1})
        m["new_by_budget"]["2"] = ["old","B"]
        m["owners"]["old"].update(owner_key="old",original_budget=2)
        with self.assertRaisesRegex(ValueError, "new control"):
            shards.partition(m, {"2":1})

    def test_both_owners_once_and_stored_counts(self):
        m, data = fixture()
        part, = shards.partition(m, {"2":2})
        # Use self-consistent observations for both masks: station 0 can survive in B.
        data["loaded"].model_input_z[:,0]=2.
        p = data["placement"]
        with patch.object(p, "predict_selected", wraps=p.predict_selected) as calls:
            arrays, owners = shards.evaluate(m,part,**data)
        self.assertEqual(calls.call_count, 2)
        data["truth_loader"].assert_called_once()
        self.assertEqual([r["daily_columns"] for r in owners], [[0,1],[2,3]])
        self.assertEqual(arrays["valid_count"][0].tolist(), [70,23]*2)
        self.assertEqual(arrays["valid_count"].sum(axis=0).tolist(), [26278,8759]*2)
        # With independent stations a failed station predicts zero, but is scored.
        self.assertEqual(arrays["model_sse"][1].tolist(), [120.,24.,408.,24.])

    def test_changed_order_or_failed_mask_before_prediction(self):
        m, data = fixture()
        part, = shards.partition(m, {"2":2})
        with self.assertRaisesRegex(ValueError, "work range"):
            shards.evaluate(m,dict(part,keys=["B","A"]),**data)
        m["owners"]["A"]["survivors"]=[0]
        with self.assertRaisesRegex(ValueError, "surviving"):
            shards.evaluate(m,part,**data)
        data["truth_loader"].assert_not_called()
