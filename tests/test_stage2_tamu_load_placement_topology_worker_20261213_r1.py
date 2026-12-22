"""Static ID joins, CSV field semantics and reachable/unavailable topology; synthetic only."""
from io import StringIO
from pathlib import Path
import sys
import unittest

import numpy as np

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"/"revision"))
import stage2_tamu_load_placement_topology_worker_20261213_r1 as w


def fixture():
    ids = np.arange(w.N,dtype=np.int64)*2+100
    held = np.arange(w.FIXED,dtype=np.int64)*5
    selected = np.setdiff1d(np.arange(w.N),held)[::-1]
    order = np.r_[selected,held[::-1]]
    arrays = dict(node_ids=ids,candidate_row_positions=selected,candidate_physical_ids=ids[selected],
                  fixed_sentinel_row_positions=held,fixed_sentinel_physical_ids=ids[held],
                  constrained_ranking_rows=order,constrained_ranked_physical_ids=ids[order])
    p = dict(case=w.CASE,ranking_task="t11470",N=w.N,K_op=w.K,candidate_capacity=w.CANDIDATES,
             fixed_sentinel_count=w.FIXED,original_budgets=w.BUDGETS,original_above_capacity_requests=5,
             baseline_extra_mandatory_physical_ids=[],fixed_sentinel_row_positions=held.tolist(),
             fixed_sentinel_physical_ids=ids[held].tolist(),
             artifacts={k+".npy":dict(shape=[n],dtype="int64") for k,n in w.AXES.items()})
    partition = dict(schema=w.IDS,state="ADOPTED_RANDOM_SENTINEL_TRAINING_IDS_PUBLISHED_ONLY",
                     scheduler_task_id="t30932",node="node003",case="three_cases",future_read=False,results=[p])
    graph = dict(schema=w.GRAPH,state="TRAINING_GRAPH_AND_NODE_STRUCTURE_PUBLISHED_ONLY",scheduler_task_id="t10578",
                 node="node006",view="full_training",scale_id="tamu_load_N1125",summary=dict(complete_topology_nodes=w.BUSES),
                 artifacts={"node_ids.npy":dict(shape=[w.N],dtype="int64")},validation_or_future_read=False)
    raw = dict(schema="stage1b_tamu_existing_load_source_transfer_20261018_r1",owner="stage1b_tamu_load_source_stream_upload_20261018_r1",
               state="TAMU_EXISTING_LOAD_SOURCE_TRANSFER_COMPLETE",target=str(w.RAW),file_count=3,payload_bytes=107115910,
               destination_readback_digests_match=True,complete_published_last=True)
    return raw,graph,partition,arrays


class TopologyTests(unittest.TestCase):
    def test_fixed_order_and_unavailable_budgets(self):
        raw,graph,partition,a = fixture()
        p = w.bind_metadata(raw,graph,partition)
        ids,chosen = w.bind_axis(p,a)
        self.assertEqual(chosen[0],w.N-1)
        self.assertEqual(len(ids)-len(chosen),113)
        a["candidate_physical_ids"][0]+=1
        with self.assertRaisesRegex(ValueError,"physical IDs"):
            w.bind_axis(p,a)
        p["original_above_capacity_requests"]=0
        with self.assertRaisesRegex(ValueError,"wrong TAMU"):
            w.bind_metadata(raw,graph,partition)

    def test_static_csv_columns_and_component_reporting(self):
        pd,nx = w.load_modules()
        bus = StringIO("label,BUS_I\na,10\nb,17\nc,20\nd,90\ne,91\n")
        branch = StringIO("BR_X,T_BUS,other,F_BUS\n2,17,0,10\n2,10,1,17\n,20,2,17\n3,91,0,90\n")
        buses,edges = w.read_static(pd,bus,branch)
        summary,dist = w.topology(nx,np.array([10,20]),np.array([0,1]),buses,edges)
        self.assertEqual([summary[k] for k in ("full_components","target_components","candidate_components")],[2,1,1])
        self.assertEqual([summary[k] for k in ("branch_rows","parallel_reductions","reactance_fallback_rows")],[4,1,1])
        self.assertAlmostEqual(dist[0,1],1.001)
        self.assertEqual(summary["artifact"]["shape"],[2,2])

    def test_disconnected_fixed_bus_cannot_be_dropped(self):
        _,nx = w.load_modules()
        rows,dist = w.topology(nx,np.array([8,10,20]),np.array([1,0]),np.array([8,10,20]),[(10,8,1.)])
        self.assertIsNone(dist)
        self.assertTrue(rows["all_candidates_reachable"])
        self.assertFalse(rows["all_targets_reachable"])
        self.assertEqual(rows["path_status"],"UNAVAILABLE_DISCONNECTED_TARGETS")
        w.check_counts(dict(topology=rows))
        rows["artifact"]={"filename":w.DISTANCE}
        with self.assertRaisesRegex(ValueError,"unavailable"):
            w.check_counts(dict(topology=rows))

    def test_only_original_static_and_id_inputs(self):
        files = w.source_inputs()
        self.assertEqual(set(files),{"raw","bus","branch","graph","partition","node_ids",*w.AXES})
        self.assertEqual([files[k]["existing_observed_size"] for k in ("bus","branch","partition")],[145710,266519,9136])
        self.assertEqual(files["candidate_row_positions"]["path"],
                         str(w.ROOT/"data"/w.IDS/"three_cases"/w.CASE/"candidate_row_positions.npy"))
        with self.assertRaisesRegex(ValueError,"new topology"):
            w.expected("t30932","node003")
