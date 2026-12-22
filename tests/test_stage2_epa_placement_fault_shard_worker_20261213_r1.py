"""Small in-memory owner slices only; no published map, queue or validation files."""
import base64
import json
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import Mock, patch
import zlib

from scripts.revision import stage2_epa_placement_fault_shard_worker_20261213_r1 as w
from scripts.revision import stage2_epa_placement_fault_map_worker_20261213_r1 as mapper
from tests.test_stage2_epa_placement_fault_shards_20261213_r1 import fixture


CASE = "L1__full_training"


def sample():
    m,data = fixture()
    m.update(pilot_task="t46055",pilot_source_tasks={"placement":"t30955"},unavailable={},
             owner_counts={"new":2,"placement_pilot":1})
    orders = {"physical_degree":[1,0]}
    for row,key,priority in zip(m["ledger"],["old","A","A_alias","B"],["random00","random01","random02","leverage"]):
        row.update(control_key=key,arm="physical_degree",priority=priority,original_budget=2,
                   nominal_percent=10,full_set_alias=False,failed_count=1,weight_numerator=1,
                   weight_denominator=1 if priority=="leverage" else 99)
    report = dict(case=CASE,schema=mapper.NAME,state=mapper.STATE,map_file="map.json",node="node003",
                  output=str(mapper.OUTPUT/CASE),nominal_weights_exact=True,future_read=False,
                  scheduler_task_id="t99973",verification_task_id="t99972",pilot_task_id=m["pilot_task"],
                  method=m["method"],views=m["views"],runtime=mapper.RUNTIME,controls=list(orders),
                  map_bytes=len(mapper.encode(m,mapper.MAP_LIMIT)),owner_counts=m["owner_counts"],unavailable={},
                  by_budget=[dict(budget=2,new_owners=2),dict(budget=3,new_owners=0)],budgets=[2,3])
    return dict(map_report=report,budget=2,start=0,stop=1),m,orders,data


class ShardWorker(TestCase):
    def test_request_and_disjoint_local_columns(self):
        req,m,orders,_ = sample()
        wire = base64.b64encode(zlib.compress(json.dumps(req).encode())).decode()
        self.assertEqual(mapper.decode_request(wire),req)
        first,refs = w.select_piece(CASE,req,m,orders)
        second,other = w.select_piece(CASE,dict(req,start=1,stop=2),m,orders)
        self.assertEqual(first["keys"]+second["keys"],["A","B"])
        self.assertEqual([r["ledger_row"] for r in refs+other],[1,2,3])
        self.assertEqual([r["weight_denominator"] for r in refs+other],[99,99,1])
        expected = w.expected(CASE,req,"t99974","node001")
        self.assertEqual(expected["output"],str(w.OUTPUT/CASE/"k0002_0000_0001"))
        self.assertEqual(expected["daily_columns"],2)
        with self.assertRaisesRegex(ValueError,"separate"):
            w.expected(CASE,req,"t99973","node001")

    def test_no_pilot_full_set_or_misbound_prefix(self):
        req,m,orders,data = sample()
        for bad in (dict(req,budget=3),dict(req,stop=3),dict(req,stop=0)):
            with self.assertRaisesRegex(ValueError,"range"):
                w.select_piece(CASE,bad,m,orders)
        with self.assertRaisesRegex(ValueError,"prefix"):
            w.select_piece(CASE,req,m,{"physical_degree":[0,1]})
        m["owners"]["A"]["source"] = "placement_pilot"
        with self.assertRaisesRegex(ValueError,"new control"):
            w.select_piece(CASE,req,m,orders)
        data["truth_loader"].assert_not_called()

    def test_only_one_prediction_for_two_references(self):
        req,m,orders,d = sample()
        part,refs = w.select_piece(CASE,req,m,orders)
        loaded,p = d["loaded"],d["placement"]
        loaded.case,loaded.sources,loaded.raw_truth_record = CASE,{},{}
        events = []
        def truth(*args):
            events.append("truth")
            return d["truth_loader"]()
        predict = p.predict_selected
        def before_truth(*args):
            events.append("prediction")
            return predict(*args)
        core = dict(files=SimpleNamespace(_array=Mock(side_effect=truth)),kernel=d["kernel"],scoring=d["scoring"])
        with patch.object(p,"predict_selected",side_effect=before_truth):
            arrays,tables,stats = w.compute({"cases":{CASE:d["cfg"]}},m,part,refs,loaded,p,d["fault"],core)
        self.assertEqual(events,["prediction","truth"])
        core["files"]._array.assert_called_once_with({},"raw_truth",{},"validation_pm25.npy",(8760,3),"float64")
        self.assertEqual(set(arrays),{"day_start_us","valid_count","model_sse","matched_reference_sse"})
        self.assertEqual(arrays["valid_count"].sum(axis=0).tolist(),[26278,8759])
        self.assertEqual([c["view"] for c in tables["columns"]],list(w.shards.VIEWS))
        self.assertEqual([r["owner_key"] for r in tables["owner_records"]],["A"])
        self.assertEqual(tables["references"],refs)
        self.assertEqual((stats["alias_rows"],stats["random_reference_rows"],stats["leverage_reference_rows"]),(1,2,0))
