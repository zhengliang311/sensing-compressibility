"""Synthetic mask summaries; no installed software, observations or launches."""
import unittest
from scripts.revision import stage2_eea_cross_pattern_worker_20261213_r1 as w
from scripts.revision import stage2_eea_remaining_availability_20261125_r1 as original


def fake_shard(index, shard):
    names = w.GROUPS[shard]
    # Use the original profile on four tiny artificial blocks via the new adapter.
    np = w.patterns.np
    blocks = tuple((v,2*i,2*i+2) for i,(v,_,_) in enumerate(w.patterns.BLOCKS))
    mask = np.ones((8,146),dtype=bool)
    rs = {name:np.roll(np.arange(146,dtype=np.int64),j) for j,name in enumerate(names)}
    data = w.patterns._profile(original,mask,rs,names,blocks,(292,)*4)
    return w.summarize(shard,f"t{900000+index}","node003",*data)


class Shards(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.reports = [fake_shard(i,key) for i,key in enumerate(w.GROUPS)]

    def test_order_independent_coverage(self):
        totals = w.coverage(self.reports[::-1])
        self.assertEqual((totals["placement_budgets"],totals["training_year_cells"]), (1224,4896))
        self.assertEqual(totals["eligible_seven_lambda_factorizations"], 4896*7)
        self.assertNotIn(w.patterns.PRIMARY, self.reports[0]["orders"])

    def test_missing_or_repeated_subfamily(self):
        with self.assertRaisesRegex(ValueError,"ten different"):
            w.coverage(self.reports[:-1]+self.reports[1:2])
        with self.assertRaisesRegex(ValueError,"identity"):
            w.coverage([dict(self.reports[0],orders=self.reports[1]["orders"])]+self.reports[1:])

    def test_annual_violation_not_pooled_away(self):
        record=self.reports[0]
        rows=record["by_order"]
        def altered(peak):
            return dict(record,by_order=[dict(rows[0],maximum_patterns=[1]*11+[peak])]+rows[1:])
        w.check_counts(altered(4096))
        with self.assertRaisesRegex(ValueError,"worst"):
            w.check_counts(altered(4097))
