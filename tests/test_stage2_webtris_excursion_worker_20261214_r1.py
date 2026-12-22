"""M25 worker boundaries and compact summaries only. No process launch or data files."""
import json
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from tests.test_stage2_webtris_excursion_assets_20261214_r1 import bundle
import stage2_webtris_excursion_worker_20261214_r1 as worker


def synthetic(view):
    wanted = worker.expected(view, "t123", "node003")
    def week(b, i):
        n = (wanted["N"]-b)*672
        return dict(week=i, unretained_count=n, flagged_count=99, valid_count=n-100,
                    flagged_valid=80, unflagged_valid=n-180, sse=600., flagged_sse=501.,
                    unflagged_sse=99., p=80/(n-100), q=501/600, max_unflagged_abs_error=4.)
    rows = [dict(budget=b, sources=sources, weeks=[week(b,1), week(b,2)])
            for b,sources in worker.assets.prefixes.budgets(view).items()]
    return wanted, dict(wanted, shrinkage_alpha=.2, covariance_rcond_lower_bound=.01,
                        budgets=rows, peak_rss_kib=81920, elapsed_seconds=3.5,
                        worker_pid=12345, started_epoch=10000.)


class FoldWorker(unittest.TestCase):
    def test_compact_roundtrip_and_empty_cases(self):
        for view in worker.assets.GRAPHS:
            wanted, result = synthetic(view)
            result["budgets"][-1]["weeks"][0].update(
                valid_count=0, flagged_valid=0, unflagged_valid=0, sse=0., flagged_sse=0.,
                unflagged_sse=0., p=None, q=None, max_unflagged_abs_error=None)
            result["budgets"][-1]["weeks"][1].update(
                sse=0., flagged_sse=0., unflagged_sse=0., q=None, max_unflagged_abs_error=0.)
            body = json.dumps(result, separators=(",",":"), allow_nan=False).encode()
            self.assertLess(len(body), 32768)
            worker.check_summary(json.loads(body), wanted)

    def test_changed_denominator_or_error_rejected(self):
        for field, value in (("sse", 599.), ("unflagged_valid", 11), ("flagged_count", 1),
                             ("max_unflagged_abs_error", 0.), ("p", 0.), ("q", None)):
            wanted, result = synthetic("train4w_hold2w")
            result["budgets"][0]["weeks"][0][field] = value
            with self.assertRaises(ValueError):
                worker.check_summary(result, wanted)

    def test_missing_alias_or_budget(self):
        for only_alias in [True, False]:
            wanted, result = synthetic("train2w_hold2w")
            if only_alias:
                result["budgets"][1]["sources"].pop()
            else:
                result["budgets"].pop(1)
            with self.assertRaises(ValueError):
                worker.check_summary(result, wanted)

    def test_read_targets_only_at_score_step(self):
        view = "train2w_hold2w"
        files = worker.assets.paths(view)
        metadata = bundle(view)
        docs = {files[k]:json.dumps(x).encode()
                for k,x in zip(("boundary_complete","manifest","graph_complete"),metadata)}
        declared = worker.assets.bind(view, *metadata)
        roles = {v:k for k,v in files.items()}
        opened = []
        def load(path, *, mmap_mode, allow_pickle):
            self.assertEqual((mmap_mode,allow_pickle), ("r",False))
            key = roles[path]
            opened.append(key)
            return SimpleNamespace(shape=tuple(declared[key]["shape"]),dtype=np.dtype(declared[key]["dtype"]))
        def evaluate(fold_name, arrays, read_held_volume):
            self.assertEqual(fold_name, view)
            self.assertEqual(set(arrays), set(declared)-{"held_volume"})
            self.assertNotIn("held_volume",opened)
            self.assertEqual(read_held_volume().shape,(1344,749))
        with patch.object(Path,"stat",return_value=SimpleNamespace(st_size=1024)), \
             patch.object(Path,"read_bytes",lambda path: docs[path.as_posix()]), \
             patch.object(np,"load",load), patch.object(worker.fold,"evaluate",evaluate):
            worker.compute(view, {})
        self.assertEqual(len(opened),12)
        self.assertEqual(opened[-1],"held_volume")
