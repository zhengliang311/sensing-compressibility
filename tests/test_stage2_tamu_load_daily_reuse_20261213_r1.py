"""TAMU daily point closure on a three-bus example, without a data reader."""
import unittest

import numpy as np

from scripts.revision import stage2_three_mature_retained_service_20261112_r1 as service
from scripts.revision import stage2_epa_88101_validation_daily_statistics_20261110_r2 as day
from scripts.revision import stage2_epa_guideline_scoring_20261109_r1 as matched


class TamuCalendar(unittest.TestCase):
    def test_two_placements_same_hour_and_fixed_target(self):
        spec=service.specification("tamu_load_l0")
        ticks=np.arange(np.datetime64(spec["start"],"us"),np.datetime64(spec["stop"],"us"),
                        np.timedelta64(spec["step_minutes"],"m"))
        self.assertEqual((len(ticks),spec["rows"],spec["unit"]),(2208,2208,"MW"))
        self.assertEqual((str(ticks[0])[:13],str(ticks[-1])[:13]),("2016-07-01T00","2016-09-30T23"))
        truth=np.tile([1.,2.,3.],(len(ticks),1))
        prediction=np.zeros_like(truth)
        mask=np.ones_like(truth,dtype=bool)
        center=np.array([1.,1.,1.])
        # Extreme forecast error only on the first hour of the final day.
        prediction[-24,2]=13.
        for observed,ordinary,normal_reference in [(0,13.,5.),(1,10.,4.)]:
            rows=np.array([observed])
            model,base=matched.matched_information_arrays(truth,prediction,mask,center,rows)
            for targets,loss,ref in [(np.arange(3),ordinary,normal_reference),(np.array([2]),9.,4.)]:
                pooled=matched.hourly_matched_score(truth,model,base,mask,targets)
                series=day.daily_statistics(truth,prediction,mask,center,rows,targets)
                self.assertEqual(day.close_totals(series,pooled),[0.,0.])
                self.assertEqual(series[0].shape,(92,))
                np.testing.assert_array_equal(series[0][:-1],24*loss)
                self.assertEqual(series[0][-1],24*loss+100-9)
                np.testing.assert_array_equal(series[1],24*ref)
                np.testing.assert_array_equal(series[2],24*len(targets))
        with self.assertRaisesRegex(ValueError,"daily raw-valid count"):
            day.close_totals(tuple(v[:-1] for v in series),pooled)


if __name__=="__main__":
    unittest.main()
