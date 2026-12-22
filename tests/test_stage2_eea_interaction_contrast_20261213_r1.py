"""Synthetic daily statistics. No actual files, old jobs or 9999-draw inference."""
from types import SimpleNamespace
import unittest

import numpy as np

from scripts.revision import stage2_eea_interaction_contrast_20261213_r1 as m
from scripts.revision import stage2_eea_matched_placement_inference_20261120_r1 as old


def fixture():
    base = list(range(131))
    orders = {name:base[shift:]+base[:shift] for name,shift in
              zip(m.ORDERS,[0,1,0,2]+[1]*98+[2],strict=True)}
    sentinels = list(range(131,146))
    mask = np.ones((8760,146),dtype=bool)
    for nodes,absent in ((base,18006),(sentinels,1508)):
        h,r = divmod(absent,len(nodes))
        mask[:h,nodes] = False
        mask[h,nodes[:r]] = False
    count = np.column_stack([mask.reshape(365,24,-1).sum((1,2)),
                             mask[:,sentinels].reshape(365,24,-1).sum((1,2))]).astype(np.int64)
    pulse = np.zeros((365,2))
    pulse[16] = (12000.,800.)
    # Alias groups use exactly the same losses. QR and primary have different
    # source sets but identical between-decoder differences.
    c = count.astype(np.float64)
    values = [(2*c,3*c,c),(5*c+pulse,4*c,2*c),(4*c,5*c,3*c)]
    owners, sample, tikhonov = {},[],[]
    for name in m.ORDERS:
        shift = orders[name][0]
        s,t,r = values[shift]
        for k in m.BUDGETS:
            key = f"eea_l0/{name}/k{k}"
            common = dict(coordinate_key=key,owner_key=owners.setdefault((shift,k),key),
                          selected_rows=orders[name][:k],views=m.VIEWS,day_start_us=m.DAYS,
                          valid_count=count,matched_reference_sse=r)
            sample.append(dict(common,model_sse=s))
            tikhonov.append(dict(common,model_sse=t))
    return orders,sentinels,mask,mask.copy(),sample,tikhonov


class Interaction(unittest.TestCase):
    def test_four_cells_nominal_weights_and_one_shared_family(self):
        args = fixture()
        weights = np.ones((4,365))
        weights[1,[0,16]] = (0.,2.)
        weights[2,[17,16]] = (0.,2.)
        weights[3,[17,16]] = (2.,0.)
        calls=[]
        def draws(**settings):
            self.assertEqual(settings,dict(quarter_days=(90,91,92,92),length=14,replicates=9999,seed=20261120))
            calls.append("draws")
            return weights
        def paired(left,right,count,w,rank):
            self.assertIs(w,weights)
            self.assertEqual(rank,9500)
            self.assertEqual(count.shape,(365,96))
            calls.append("paired")
            return old.simultaneous(left,right,count,w,3)  # only four synthetic draws
        rows,critical = m.infer(*args,SimpleNamespace(common_draw_weights=draws,simultaneous=paired))
        self.assertEqual(calls,["draws","paired"])
        self.assertEqual([(r["control"],r["budget"],r["view"]) for r in rows],
                         [(a,k,v) for a in m.CONTROLS for k in m.BUDGETS for v in m.VIEWS])
        draws = 2.+weights[:,16,None]*[12000.,800.]/(weights@args[4][0]["valid_count"])
        points = 2.+np.array([12000.,800.])/m.TOTALS
        scales = draws.std(axis=0,ddof=1)
        expected = sorted(np.max(np.abs((draws-points)/scales),axis=1))[2]
        self.assertAlmostEqual(critical,expected,places=11)
        for i in (0,1):
            r = rows[i]
            self.assertAlmostEqual(r["interaction"],points[i])
            self.assertAlmostEqual(r["bootstrap_sd"],scales[i])
            self.assertAlmostEqual(r["simultaneous_lower"],points[i]-expected*scales[i])
            self.assertEqual(r["classification"],"positive")
            self.assertEqual(rows[24+i]["interval_status"],"structural_zero")
            self.assertEqual(rows[48+i]["interval_status"],"unavailable_zero_variance")
            self.assertIsNone(rows[48+i]["simultaneous_lower"])
            random = rows[72+i]
            self.assertAlmostEqual(random["interaction"],98*points[i]/99)
            self.assertAlmostEqual(random["sample_control_mse"],(98*r["sample_control_mse"]+4)/99)
            self.assertAlmostEqual(random["sample_control_rmse"]**2,random["sample_control_mse"])

    def test_reject_unpaired_masks_and_equal_set_with_inconsistent_losses(self):
        args = fixture()
        args[3][[0,20*24],0] = args[3][[20*24,0],0]
        with self.assertRaisesRegex(ValueError,"hourly"):
            m.infer(*args,None)
        args[3][:] = args[2]
        sample = args[4]
        sample[24]["model_sse"] = sample[12]["model_sse"]
        with self.assertRaisesRegex(ValueError,"alias losses"):
            m.infer(*args,None)

    def test_no_partial_family_or_unpaired_day_or_reference(self):
        args = fixture()
        sample,tik = args[-2:]
        for delta in (dict(day_start_us=m.DAYS[::-1]),dict(valid_count=tik[0]["valid_count"][::-1]),
                      dict(owner_key="wrong"),dict(matched_reference_sse=tik[0]["matched_reference_sse"]*2)):
            first = dict(tik[0],**delta)
            with self.assertRaises(ValueError):
                m.infer(*args[:4],sample,[first,*tik[1:]],None)
        with self.assertRaises(ValueError):
            m.infer(*args[:4],sample[:48],tik[:48],None)
        invalid = sample[0]["model_sse"].copy()
        invalid[50,1] = np.nan
        sample[0]["model_sse"] = invalid
        with self.assertRaisesRegex(ValueError,"invalid daily"):
            m.infer(*args,None)


if __name__=="__main__":
    unittest.main()
