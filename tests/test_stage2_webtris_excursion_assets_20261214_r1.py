"""Synthetic copies of the two producers' JSON shapes. No array I/O."""
from datetime import datetime, timedelta
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"scripts/revision"))
import stage2_webtris_excursion_assets_20261214_r1 as a


def bundle(view):
    rows, n, k, task = (1344, 749, 73, "t8398") if view == "train2w_hold2w" else (2688, 746, 109, "t8399")
    first = datetime(2024, 1, 1)
    step = timedelta(minutes=15)
    last = first + (rows-1)*step
    unit = "vehicles_per_15_minute_reporting_interval"
    summary = dict(name=view, retained_stations=n, train_rows=rows, held_rows=1344,
        train_first=first.isoformat(timespec="microseconds"), train_last=last.isoformat(timespec="microseconds"),
        held_first=(last+step).isoformat(timespec="microseconds"),
        held_last=(last+timedelta(weeks=2)).isoformat(timespec="microseconds"),
        held_role="training_internal_roll_forward_only", raw_flow_unit=unit,
        eligibility="this_view_training_completeness_at_least_0.70",
        model_signal="log1p_volume_centered_by_this_view_training_observed_mean",
        fitting_initial_gap_fill="training_observed_log1p_mean_then_forward_fill",
        held_fill="last_training_or_current_or_earlier_held_observation_only",
        scoring_truth="raw_observed_volume_mask_only")
    common = dict(schema=a.SCHEMA, scale_id="webtris_m25_L0", source_unit=unit,
        source=str(a.ROOT/"data/stage1b_webtris_m25_raw_20261017_r1"),
        source_scope=str(a.BOUNDARY/"source_input_scope.json"),
        old_full_window_completeness_or_interpolated_cache_used=False,
        validation_or_future_volume_cells_numerically_parsed=False)
    boundary = dict(common, scheduler_task_id="t7278", state="TRAINING_BOUNDARY_PUBLISHED_ONLY",
                    views={view:summary.copy()})
    files = {"node_ids.npy":dict(shape=[n],dtype="<U5"),
             "train_center_log1p_volume.npy":dict(shape=[n],dtype="float64")}
    for label, count in (("train",rows),("held_training",1344)):
        files[label+"_timestamps_us.npy"] = dict(shape=[count],dtype="int64")
        for suffix in ("model_input_centered_log1p","volume","observed"):
            files[label+"_"+suffix+".npy"] = dict(shape=[count,n],dtype="bool" if suffix=="observed" else "float64")
    manifest = dict(common, summary=summary, artifacts=files)
    source = a.BOUNDARY/view
    graph = dict(schema="stage1b_webtris_traffic_training_graph_20261018_r1", scheduler_task_id=task,
        state="TRAINING_GRAPH_AND_NODE_STRUCTURE_PUBLISHED_ONLY", source_view=str(source),
        source_unit=unit, scale_id="webtris_m25_L0", view=view, source_manifest=str(source/"manifest.json"),
        source_model_input=str(source/"train_model_input_centered_log1p.npy"),
        raw_observation_mask=str(source/"train_observed.npy"), held_block_read=False, validation_or_future_read=False,
        summary=dict(physical_node_count=n,K_op=k,epsilon=.05,fitting_rows=rows,sampling_minutes=15,
                     first_fitting_timestamp_us=1704067200000000,
                     last_fitting_timestamp_us=1704067200000000+(rows-1)*900000000,
                     resolved=True,complete_spectrum=True),
        artifacts={"node_ids.npy":dict(shape=[n],dtype="<U5"),"node_basis.npy":dict(shape=[n,n],dtype="float64")})
    return boundary,manifest,graph


class Assets(unittest.TestCase):
    def test_two_fold_dependencies(self):
        for view, n in (("train2w_hold2w",749),("train4w_hold2w",746)):
            p = a.paths(view)
            self.assertEqual(len(p), 15)
            self.assertEqual(p["held_volume"], str(a.BOUNDARY/view/"held_training_volume.npy"))
            self.assertEqual(p["basis"], str(a.ROOT/"data"/("stage1b_webtris_traffic_graph_20261018_r1__"+view)/"node_basis.npy"))
            required = a.bind(view,*bundle(view))
            self.assertEqual(set(required), set(p)-{"boundary_complete","manifest","graph_complete"})
            self.assertEqual(required["held_volume"], dict(shape=[1344,n],dtype="float64"))
            self.assertEqual(required["basis"]["shape"], [n,n])
        with self.assertRaises(ValueError):
            a.paths("full_training")

    def test_wrong_graph_task_source_or_held_access(self):
        view = "train2w_hold2w"
        for change in (dict(scheduler_task_id="t8399"),dict(held_block_read=True),
                       dict(source_model_input=a.paths("train4w_hold2w")["train_model"])):
            b,m,g = bundle(view)
            g.update(change)
            with self.assertRaisesRegex(ValueError, "graph provenance"):
                a.bind(view,b,m,g)

    def test_wrong_calendar_basis_and_scoring_mask(self):
        view = "train4w_hold2w"
        b,m,g = bundle(view)
        b["views"][view]["held_first"] = m["summary"]["held_first"] = "2024-01-15T00:00:00.000000"
        with self.assertRaisesRegex(ValueError, "calendar"):
            a.bind(view,b,m,g)
        b,m,g = bundle(view)
        g["artifacts"]["node_basis.npy"]["shape"] = [746,109]
        with self.assertRaisesRegex(ValueError, "basis"):
            a.bind(view,b,m,g)
        b,m,g = bundle(view)
        m["artifacts"]["held_training_observed.npy"]["dtype"] = "float64"
        with self.assertRaisesRegex(ValueError, "held_observed"):
            a.bind(view,b,m,g)
