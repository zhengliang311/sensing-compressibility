"""No PETSc runtime, eigenproblem or dataset. Simulated scalar returns only."""
import io
import json
import math
import unittest
from types import SimpleNamespace as NS
from unittest.mock import Mock

from scripts.revision import stage1_v10k_seq8_reference_observables_20261213_r1 as ref


class Reference(unittest.TestCase):
    def setUp(self):
        self.eps = Mock()
        self.eps.getConvergedReason.return_value = 1
        self.eps.getConverged.return_value = 32
        self.eps.getIterationNumber.return_value = 2
        self.vector = object()
        self.slepc = NS(EPS=NS(ErrorType=NS(RELATIVE=object())))
        self.val = [4*math.sin(math.pi*k/512)**2 for k in range(96, 64, -1)]
        self.err = [1e-10]*32
        self.eps.getEigenpair.side_effect = lambda i, v: self.val[i]
        self.eps.computeError.side_effect = lambda i, metric: self.err[i]

    def report(self):
        return ref.solution_summary(self.eps, self.slepc, self.vector)

    def test_reversed_returns_keep_residual_and_original_index(self):
        self.err[17] = 1e-7
        r = self.report()
        self.assertTrue(r["spectral_quality"])
        self.assertEqual(r["ordered_pairs"][14], [79, 17, self.val[17], 1e-7])
        self.eps.computeError.assert_any_call(17, self.slepc.EPS.ErrorType.RELATIVE)
        self.eps.getEigenpair.assert_any_call(17, self.vector)
        self.assertEqual(self.eps.computeError.call_count, 32)

    def test_count_is_not_coverage(self):
        self.val[4] = self.val[5]
        r = self.report()
        self.assertEqual(r["failed_expected_indices"], [92])
        self.assertFalse(r["spectral_quality"])

    def test_bad_interior_residual_and_endpoint(self):
        self.err[15] = 1.01e-7
        self.assertEqual(self.report()["failed_expected_indices"], [81])
        self.err[15] = 1e-10
        self.val[-1] = ref.interval()[0] + 1e-9
        r = self.report()
        self.assertLess(r["endpoint_gaps"][0], 1e-8)
        self.assertFalse(r["spectral_quality"])

    def test_no_sampling_failed_run_or_accepting_nonfinite(self):
        self.eps.getConvergedReason.return_value = -1
        self.assertFalse(self.report()["spectral_quality"])
        self.eps.getConvergedReason.return_value = 1
        self.eps.getConverged.return_value = 31
        self.assertFalse(self.report()["spectral_quality"])
        self.eps.getEigenpair.assert_not_called()
        self.eps.getConverged.return_value = 32
        self.err[10] = float("nan")
        self.assertEqual(self.report()["failure"], "invalid_real_pair")


class Timing(unittest.TestCase):
    def setUp(self):
        self.events = {k: Mock() for k in ref.EVENTS}
        for e in self.events.values():
            e.getPerfInfo.return_value = {"count": 1, "time": 1.0}
        self.log = io.StringIO()

    def test_inclusive_and_reset(self):
        def operation():
            for name in ("MatSolve", "PCApply", "KSPSolve"):
                self.events[name].getPerfInfo.return_value = {"count": 2, "time": 1.25}
        r = ref.record_phase("solve", operation, self.events, self.log)
        self.assertEqual(r["inclusive"]["MatSolve"], {"calls": 1, "seconds": .25})
        self.assertEqual(r["inclusive"]["PCSetUp"]["calls"], 0)
        self.assertIsNone(r["independent_inertia_seconds"])
        def reset():
            self.events["MatSolve"].getPerfInfo.return_value = {"count": 0, "time": 0.}
        with self.assertRaisesRegex(ValueError, "counter reset"):
            ref.record_phase("setup", reset, self.events, self.log)

    def test_interrupted_phase_has_only_flushed_entry(self):
        stream = Mock(wraps=self.log)
        def stop():
            stream.flush.assert_called_once()
            raise TimeoutError()
        with self.assertRaises(TimeoutError):
            ref.record_phase("setup", stop, self.events, stream)
        self.assertEqual(json.loads(self.log.getvalue())["state"], "enter")
