"""Small synthetic training coordinates only."""
import json
import unittest
from unittest.mock import patch

import numpy as np

from scripts.revision import stage2_webtris_m25_training_gain_20261213_r1 as gain
from scripts.revision import stage2_webtris_m25_training_support_20261213_r1 as support
from scripts.revision import stage2_webtris_raw_training_mean_20261111_r1 as raw_binding
from scripts.revision import stage2_train_only_sample_lmmse_validation as core


def example():
    # Target 4, three named inputs 2,1,3; retained order 0,2,1. One empty mask.
    raw = np.array([[1,2,0,4,0], [np.nan,np.nan,np.nan,7,1],
                    [3,1,8,2,100], [2,np.nan,1,5,0],
                    [2,np.nan,0,0,1], [0,0,3,3,2]],dtype=float)
    cols,probes = np.array([0,2,1]),np.array([2,1,3,4])
    mask = np.isfinite(raw)
    bits,labels = np.unique(np.packbits(mask[:,cols],axis=1,bitorder="little"),axis=0,return_inverse=True)
    cov = np.eye(5)
    cov[4,:3] = [0.15,-0.2,0.5]
    cov[:3,4] = cov[4,:3]
    cov[1,2] = cov[2,1] = 0.3
    return dict(core=core,raw=raw,mask=mask,cols=cols,probes=probes,center=np.array([1,2,1,0,0.1]),
                mean=np.array([0.23,0.07,0.01,0.,-0.5]),covariance=cov,rcond=0.01,
                bits=bits,labels=labels.reshape(-1),week=2)


class TestTrainingGain(unittest.TestCase):
    def test_original_sources_training_only(self):
        files = gain.source_inputs(support,raw_binding)
        self.assertEqual(set(files)-set(support.source_inputs(raw_binding)),set(gain.EXTRA)|{"fit_complete","profile_complete"})
        self.assertTrue(files["fit_ids"]["path"].endswith(gain.FIT+"/webtris_l0/physical_node_ids.npy"))
        self.assertTrue(files["pattern_bits"]["path"].endswith(gain.PROFILE+"/webtris_l0/pattern_bits.npy"))
        self.assertFalse(any("validation" in f["path"] or "prediction" in f["path"] for f in files.values()))

    def test_pooled_patterns_signed_decomposition_and_prior_weeks(self):
        a = example()
        with patch.object(np.linalg,"cholesky",wraps=np.linalg.cholesky) as solve:
            report,tables = gain._diagnose(**a)
            self.assertEqual(solve.call_count,2)
        json.dumps(report,allow_nan=False)
        self.assertEqual((report["patterns"],report["nonempty"]),(3,2))
        self.assertEqual(report["weeks"][0]["no_history"],2)
        self.assertIsNone(report["weeks"][0]["below"])
        self.assertEqual(report["weeks"][1]["earlier_log_range"],[0.,np.log1p(1.)])
        self.assertEqual(report["weeks"][2]["prior_observed"],4)
        self.assertEqual(report["weeks"][0]["named_available"],[1,1,0])
        self.assertTrue(np.isnan(tables["gain_l1"][1]))
        self.assertLess(tables["fitted_volume"][1],0.)
        for i,row in enumerate(a["raw"]):
            seen = a["cols"][a["mask"][i,a["cols"]]]
            b = np.linalg.solve(a["covariance"][np.ix_(seen,seen)],a["covariance"][seen,4]) if len(seen) else np.empty(0)
            product = (np.log1p(row[seen])-a["center"][seen]-a["mean"][seen])*b
            split = np.zeros(5)
            split[seen] = product
            np.testing.assert_allclose(tables["signed_terms"][i],split[[2,1,3,0]],atol=1e-14)
            self.assertAlmostEqual(tables["fitted_volume"][i],np.expm1(-0.4+sum(product)))
            if len(seen):
                self.assertAlmostEqual(tables["gain_l1"][i],sum(abs(b)))

    def test_pattern_or_target_mismatch_and_failure_coordinate(self):
        a = example()
        a["labels"][0] = a["labels"][1]
        with self.assertRaisesRegex(ValueError,"pattern assignment"):
            gain._diagnose(**a)
        a = example()
        a["probes"][-1] = 0
        with self.assertRaisesRegex(ValueError,"unretained"):
            gain._diagnose(**a)
        a = example()
        a["covariance"][0,0] = -1.
        with self.assertRaisesRegex(FloatingPointError,"k=3 pattern=.*first_row="):
            gain._diagnose(**a)
        a = example()
        a["center"][-1] = 800.
        with self.assertRaisesRegex(FloatingPointError,"k=3 pattern=.*row=0 nonfinite"):
            gain._diagnose(**a)


if __name__=="__main__":
    unittest.main()
