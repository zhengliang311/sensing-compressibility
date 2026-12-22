"""Synthetic import metadata and ID-only TAMU joins; no service execution."""
from pathlib import Path
from types import SimpleNamespace as NS
import unittest
from unittest.mock import patch

import numpy as np

from scripts.revision import stage2_tamu_load_position_sources_20261213_r1 as s
from tests.test_stage2_tamu_load_placement_topology_worker_20261213_r1 import fixture
from tests.test_stage2_tamu_load_position_owners_20261213_r1 import inputs, plan, service, worker


class Sources(unittest.TestCase):
    def test_declarations_and_id_only_join(self):
        files = s.source_inputs(service, worker)
        self.assertEqual(len(files), 42)
        self.assertEqual(len({item["path"] for item in files.values()}), 42)
        self.assertEqual(files["primary_complete"]["existing_observed_size"], 18030)
        self.assertEqual(files["placement_complete"]["existing_observed_size"], 7026)
        self.assertEqual(files["sentinel_complete"]["existing_observed_size"], 9136)
        self.assertEqual([k for k, r in files.items() if "/k00" in r["path"]],
                         ["primary_score", "primary_prediction"])
        self.assertTrue(files["primary_prediction"]["path"].endswith("/k0023/prediction_original.npy"))
        self.assertNotIn("distance", files)
        raw, graph, _, _ = fixture()
        data = inputs()
        data["primary"]["results"][0]["views"] = {"kept": True}
        data["primary"]["results"][1]["views"] = {"omitted": True}
        metadata = dict(transfer_complete=raw, graph_complete=graph, sentinel_complete=data["partition"],
                        primary_complete=data["primary"], placement_complete=data["complete"],
                        placement_orders=data["record"])
        axes = {s.SHARED.get(k,k): v for k,v in data["axes"].items()}
        with patch.object(service, "_compute_node"), \
             patch.object(s,"read_json",side_effect=lambda _, key:metadata.pop(key)), \
             patch.object(s,"read_array",side_effect=lambda _, key:axes.pop(key)):
            meta = s.read_id_inputs(files, NS(service=service, placement=worker))
        self.assertFalse(metadata or axes)
        self.assertEqual(meta.primary["results"][0]["views"], {"kept":True})
        self.assertEqual(meta.primary["results"][1], {"budget":56})
        result = plan.bind_owners(worker, service, **vars(meta), task=data["task"], node=data["node"])
        self.assertEqual(result["paired_points_planned"], 66)

    def test_original_import_closure_and_wrong_transitive_path(self):
        paths = {key: Path(s.SNAPSHOTS/folder/(name+".py")) for key,(folder,name,_) in s.CODE.items()}
        sizes = {p:s.CODE[k][2] for k,p in paths.items()}
        stubs = {key:NS(__file__=str(p), ROOT=s.ROOT, PYTHON=s.PYTHON, NODES=s.NODES) for key,p in paths.items()}
        stubs["placement"].placement = stubs["placement_core"]
        stubs["placement"].coverage = stubs["coverage"]
        stubs["coverage"].order = stubs["order"]
        stubs["coverage"].topology = stubs["topology"]
        stubs["topology"].paths = stubs["paths"]
        stubs["topology"].bind_axis, stubs["topology"].bind_metadata = worker.coverage.topology.bind_axis, worker.coverage.topology.bind_metadata
        stubs["daily"].__dict__.update(NAME=s.DAILY, CLOSURE_RTOL=1e-12, CLOSURE_ATOL=1e-8,
                                       daily_statistics=lambda:None, close_totals=lambda:None)
        stubs["service"].__dict__.update(load_math=lambda:None,
            _modules=lambda:{k:stubs[k] for k in service.MODULE_NAMES},
            load_case=service.load_case, predict_coordinate=service.predict_coordinate, score_coordinate=service.score_coordinate)
        stubs["metrics"].guided_ranking = stubs["guided"]
        stubs["prefix"].math_core = stubs["lmmse"]
        def spec(_, path):
            return NS(key=next(k for k,p in paths.items() if p==path), loader=NS(exec_module=lambda m:None))
        with patch.object(Path,"resolve",lambda p:p), patch.object(Path,"stat",lambda p:NS(st_size=sizes[p])), \
             patch.object(s.importlib.util,"spec_from_file_location",side_effect=spec), \
             patch.object(s.importlib.util,"module_from_spec",side_effect=lambda entry:stubs[entry.key]):
            self.assertIs(s.load_modules().placement, stubs["placement"])
            stubs["guided"].__file__ = str(paths["order"])
            with self.assertRaisesRegex(ValueError,"interfaces"):
                s.load_modules()

    def test_bound_summary_size_and_saved_prediction_calendar(self):
        files = s.source_inputs(service,worker)
        with patch.object(Path,"stat",lambda p:NS(st_size=18029)):
            with self.assertRaisesRegex(ValueError,"file size"):
                s.read_json(files,"primary_complete")
        with patch.object(s,"_path",return_value="unused"), patch.object(np,"load",return_value=np.zeros((2207,1))):
            with self.assertRaisesRegex(ValueError,"wrong t30946"):
                s.read_array(files,"primary_prediction")
