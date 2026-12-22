"""TAMU L0 / 23 retained load buses: four deterministic positions, one fixed fit.

Publish daily statistics once per numerical owner. Positive gains favor the
original primary; segment omissions describe this window.
"""
import argparse
from copy import copy
import json
import math
import os
from pathlib import Path
import re
import socket
import sys
import time

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import stage2_tamu_load_position_owners_20261213_r1 as owners
import stage2_tamu_load_position_sources_20261213_r1 as sources


NAME = "stage2_tamu_load_position_pilot_worker_20261213_r1"
STATE = "TAMU_LOAD_VALIDATION_POSITION_PILOT_PUBLISHED_PENDING_ACCEPTANCE"
ROOT, CASE, GROUP = sources.ROOT, sources.CASE, "position_k0023"
SNAPSHOT, OUTPUT = ROOT/"code_snapshots"/NAME, ROOT/"data"/NAME
NODES, PYTHON, RUNTIME, RESOURCES = sources.NODES, sources.PYTHON, sources.RUNTIME, sources.RESOURCES
ARMS = [owners.PRIMARY, owners.DEGREE, owners.COVERAGE, owners.QR]
VIEWS = owners.VIEWS
K, DAYS, SHAPE = 23, 92, (2208, 1125)
DAY_N = [27000, 2712]
BACK, FORWARD = "maximum_normalized_backward_error", "maximum_conservative_forward_error_bound"
START, STOP = "2016-07-01T00:00:00", "2016-10-01T00:00:00"


def expected(task, node):
    if (node not in NODES or not re.fullmatch(r"t[0-9]+", task)
            or task in ("t10578","t11470","t28706","t30922","t30932","t30946","t46079","t46111","t46114")):
        raise ValueError("new TAMU pilot and approved compute node required")
    return dict(schema=NAME, state=STATE, scheduler_task_id=task, node=node, case=CASE, group=GROUP,
                uid=1004, gid=1008, runtime=RUNTIME, output=str(OUTPUT/CASE), method="sample_lmmse",
                placement_task="t46114", placement_node="node001", partition_task="t30932", fit_task="t30922",
                primary_task="t30946", input_task="t28706", graph_task="t10578", coverage_task="t46111",
                N=1125, candidate_capacity=1012, sentinel_count=113, budget=K, unit="MW",
                primary_views=VIEWS, order_names=ARMS, validation_interval=[START, STOP], validation_rows=2208,
                time_basis="source_unspecified_preserved_calendar_labels", daily_count=DAY_N, days=DAYS,
                segment_days=[7]*13+[1], segment_index_from=0, gain="(control_SSE-primary_SSE)/valid_count_MW2",
                raw_valid_truth_only=True, same_information_reference=True, primary_prediction_reused=True,
                training_or_ID_redraw=False, future_read=False, formal_inference_or_count_selection=False,
                scientific_acceptance=False)


def bind(modules, meta, loaded):
    """One joined original service context; only the candidate permutation varies."""
    plan = owners.bind_owners(modules.placement, modules.service, **vars(meta), task="t46114", node="node001")
    ledger = [r for r in plan["ledger"] if r["budget"] == K]
    b = loaded.binding
    ticks = np.arange(np.datetime64(START, "us"), np.datetime64(STOP, "us"),
                      np.timedelta64(60, "m")).astype(np.int64)
    if (plan["held"] or [r["order_name"] for r in ledger] != ARMS
            or b.case != CASE or b.spec != modules.service.specification(CASE)
            or not np.array_equal(b.physical_ids, meta.axes["node_ids"])
            or not np.array_equal(b.complete_ranking, meta.axes["constrained_ranking_rows"])
            or not np.array_equal(b.sentinel_rows, meta.axes["fixed_sentinel_row_positions"])
            or loaded.timestamps.dtype != np.int64 or not np.array_equal(loaded.timestamps, ticks)
            or loaded.mask.shape != SHAPE or loaded.mask.dtype != np.bool_ or not loaded.mask.all()):
        raise ValueError("TAMU original time, mask, axes or four-arm eligibility differs")
    panels = {}
    for row in ledger:
        name = row["order_name"]
        if row["status"] == "exact_set_alias":
            continue
        panel = loaded
        if name != owners.PRIMARY:
            panel = copy(loaded)
            panel.binding = copy(b)
            # Preserve the original ranked sentinel tail, not the sorted storage order.
            panel.binding.complete_ranking = np.r_[np.asarray(meta.record["orders"][name], dtype=np.int64),
                                                   b.complete_ranking[1012:]]
            panel.binding.spec = dict(b.spec, placement=name)
            del panel.binding.spec["output"], panel.binding.spec["complete"]
        prefix = panel.binding.complete_ranking[:K]
        if prefix.tolist() != row["selected_rows"] or b.physical_ids[prefix].tolist() != row["selected_physical_ids"]:
            raise ValueError("selected original row or BUS_I prefix differs")
        panels[row["owner_key"]] = panel
    return ledger, panels


def _diagnostics(d):
    if not 0 <= d[BACK] <= 1e-10 or not 0 <= d[FORWARD] <= 1e-4:
        raise ValueError("original numerical limits exceeded")


def predict_new(service, ledger, panels, directory):
    """No scoring truth argument. Do not invoke the predictor for aliases or the primary."""
    saved = {}
    for r in ledger:
        if r["status"] != "new_owner_required":
            continue
        key = r["coordinate_key"]
        pred, ids, diag = service.predict_coordinate(panels[key], K)
        _diagnostics(diag)
        if (pred.dtype != np.float64 or pred.shape != SHAPE or not np.isfinite(pred).all()
                or ids.tolist() != r["selected_physical_ids"]):
            raise ValueError("new prediction dimensions, coverage or physical IDs differ")
        path = directory/r["order_name"]
        path.mkdir()
        with (path/"prediction_original.npy").open("xb") as stream:
            np.save(stream, pred, allow_pickle=False)
        saved[key] = diag
    return saved


def daily_arrays(daily, loaded, prediction, truth, score):
    """Close each daily series to the owner's published raw-valid point."""
    b = loaded.binding
    selected = b.complete_ranking[:K]
    if ((score["case"],score["budget"],score["unit"]) != (CASE,K,"MW")
            or score["selected_physical_ids"] != b.physical_ids[selected].tolist()
            or score["fixed_sentinel_physical_ids"] != b.physical_ids[b.sentinel_rows].tolist()
            or [s["physical_id"] for s in score["sites"]] != b.physical_ids.tolist()
            or any(s["observed_count"] != SHAPE[0] for s in score["sites"])):
        raise ValueError("owner score physical axes or counts differ")
    arrays = {}
    for i, (view, nodes) in enumerate(zip(VIEWS, (np.arange(SHAPE[1]), b.sentinel_rows), strict=True)):
        point = score["views"][view]
        series = daily.daily_statistics(truth, prediction, loaded.mask, b.training_mean_original, selected, nodes)
        if (series[2].shape != (DAYS,) or not np.all(series[2] == DAY_N[i])
                or point["prediction_coverage_given_observed_truth"] != 1.):
            raise ValueError("original daily counts or prediction coverage differ")
        daily.close_totals(series, point)
        arrays[view] = series
    return {key: np.column_stack([arrays[v][i] for v in VIEWS])
            for i, key in enumerate(("model_sse", "matched_reference_sse", "valid_count"))}


def published_daily(path, arrays):
    """Form all reported contrasts from the same daily series that the join will consume."""
    with path.open("xb") as stream:
        np.savez(stream, **arrays)
    with path.open("rb") as stream, np.load(stream, allow_pickle=False) as saved:
        stored = {key:saved[key] for key in saved.files}
    if stored.keys()!=arrays.keys() or any(not np.array_equal(stored[k],a) for k,a in arrays.items()):
        raise ValueError("published daily losses or counts differ from the owner")
    return stored


def _points(arrays):
    return {v: dict(n=int(arrays["valid_count"][:,i].sum()), model_sse=float(arrays["model_sse"][:,i].sum()),
                    matched_reference_sse=float(arrays["matched_reference_sse"][:,i].sum()),
                    rmse_mw=math.sqrt(arrays["model_sse"][:,i].sum()/(DAYS*DAY_N[i])))
            for i,v in enumerate(VIEWS)}


def compare(primary, control):
    """Signed paired losses over all 92 days, omitting each full week and then the last day."""
    if not np.array_equal(primary["valid_count"], control["valid_count"]):
        raise ValueError("paired daily counts differ")
    contrasts = {}
    for i, view in enumerate(VIEWS):
        a, b = primary["model_sse"][:,i], control["model_sse"][:,i]
        counts = primary["valid_count"][:,i]
        delta = b-a
        pooled = math.fsum(delta)/int(counts.sum())
        omitted = []
        for start in range(0,DAYS,7):
            keep = np.ones(DAYS, dtype=bool)
            keep[start:start+7] = False
            n = int(counts[keep].sum())
            gain = math.fsum(delta[keep])/n
            # Close each omitted estimate plus its excluded segment to the pooled pair.
            if not math.isclose(gain*n + math.fsum(delta[~keep]), pooled*int(counts.sum()),
                                rel_tol=1e-12, abs_tol=1e-8):
                raise ValueError("segment does not close to fixed-window sum")
            omitted.append(gain)
        contrasts[view] = dict(gain_mw2=pooled, omit_gain_mw2=omitted,
                               sign_flips=[j for j,x in enumerate(omitted) if x<0<pooled or x>0>pooled],
                               zero_ties=[j for j,x in enumerate(omitted) if x==0], pooled_tie=pooled==0)
    return contrasts


def check_counts(report):
    results = report["results"]
    if [r["order_name"] for r in results] != ARMS:
        raise ValueError("incomplete TAMU pilot")
    selected, aliases, owners_by_key = {}, {}, {}
    for row in results:
        name, prefix, buses = row["order_name"], row["selected_rows"], row["selected_physical_ids"]
        key = f"{CASE}/{name}/k{K}"
        owner = selected.setdefault(tuple(sorted(buses)), key)
        status = "primary_reuse" if name==owners.PRIMARY else ("exact_set_alias" if owner!=key else "new_prediction")
        if (row["coordinate_key"]!=key or row["owner_key"]!=owner or row["status"]!=status
                or len(prefix)!=K or len(set(prefix))!=K or not 0<=min(prefix)<=max(prefix)<1125
                or len(buses)!=K or len(set(buses))!=K or set(row["points"])!=set(VIEWS)):
            raise ValueError("wrong owner or prefix")
        if key == owner:
            _diagnostics(row["numerical_diagnostics"])
            owners_by_key[key] = row
        else:
            aliases[key] = owner
            if row["points"] != owners_by_key[owner]["points"] or row["numerical_diagnostics"] is not None:
                raise ValueError("alias differs from its owner")
        for i, view in enumerate(VIEWS):
            pt = row["points"][view]
            if (pt["n"] != DAYS*DAY_N[i] or not 0 <= pt["model_sse"] < math.inf
                    or not 0 <= pt["matched_reference_sse"] < math.inf
                    or not math.isclose(pt["rmse_mw"], math.sqrt(pt["model_sse"]/pt["n"]), rel_tol=1e-12)):
                raise ValueError("incomplete TAMU pooled totals")
            if name == owners.PRIMARY:
                continue
            ref = results[0]["points"][view]
            c = row["contrasts"][view]
            gain, values = c["gain_mw2"], c["omit_gain_mw2"]
            if (not math.isclose(gain*pt["n"],pt["model_sse"]-ref["model_sse"],
                                 rel_tol=1e-12,abs_tol=1e-8)
                    or len(values)!=14 or not all(map(math.isfinite,values))
                    or c["pooled_tie"]!=(gain==0) or c["zero_ties"]!=[j for j,x in enumerate(values) if x==0]
                    or c["sign_flips"]!=[j for j,x in enumerate(values) if x<0<gain or x>0>gain]):
                raise ValueError("paired pilot difference or omission counts differ")
    if report["new_predictions"] != len(owners_by_key)-1 or report["aliases"] != aliases:
        raise ValueError("owner totals differ")


def publish(task, node, modules, started):
    import resource
    report = expected(task,node)
    service = modules.service
    files = sources.source_inputs(service, modules.placement)
    meta = sources.read_id_inputs(files, modules)
    loaded = service.load_case(CASE)
    ledger, panels = bind(modules,meta,loaded)
    directory = Path(report["output"])
    directory.mkdir(parents=True, exist_ok=False)
    service._write_json(directory/"prefixes.json", ledger)
    saved = predict_new(service,ledger,panels,directory)
    # Open truth and the original per-site score file only after new predictions are saved.
    truth = service._array(loaded.sources,"truth",loaded.truth_artifacts)
    daily, results, aliases = {}, [], {}
    for entry in ledger:
        key, owner, name = entry["coordinate_key"], entry["owner_key"], entry["order_name"]
        directory_arm = directory/name
        row = dict(entry, numerical_diagnostics=None)
        if key == owner:
            panel = panels[key]
            if name == owners.PRIMARY:
                directory_arm.mkdir()
                prediction = sources.read_array(files, "primary_prediction")
                score = sources.read_json(files, "primary_score")
                original = meta.primary["results"][0]
                if original["budget"] != K or service.summary_views(score["views"]) != original["views"]:
                    raise ValueError("t30946 score and original small report disagree")
                row["numerical_diagnostics"] = original["numerical_diagnostics"]
            else:
                prediction = np.load(directory_arm/"prediction_original.npy", mmap_mode="r", allow_pickle=False)
                score = service.score_coordinate(panel, K, prediction, truth)
                service._write_json(directory_arm/"score.json", score)
                row.update(status="new_prediction", numerical_diagnostics=saved[key])
            arrays = daily_arrays(modules.daily,panel,prediction,truth,score)
            daily[key] = published_daily(directory_arm/"daily.npz", arrays)
        else:
            aliases[key] = owner
        row["points"] = _points(daily[owner])
        if name != owners.PRIMARY:
            row["contrasts"] = compare(daily[ledger[0]["owner_key"]], daily[owner])
        results.append(row)
    report.update(results=results, aliases=aliases, new_predictions=len(saved))
    check_counts(report)
    report.update(elapsed_seconds=time.monotonic()-started,
                  peak_rss_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)
    service._write_json(directory/"complete.json",report,small=True)
    return report


def main():
    import resource
    import scipy
    parser = argparse.ArgumentParser(allow_abbrev=False)
    parser.add_argument("--case",choices=[CASE],required=True)
    parser.add_argument("--write",action="store_true",required=True)
    parser.parse_args()
    task,node = os.environ.get("SCHEDULEURM_TASK_ID",""),socket.gethostname().split(".",1)[0]
    target = Path(expected(task,node)["output"])
    if (not os.environ.get("SCHEDULEURM_LAUNCH_TOKEN") or (os.getuid(),os.getgid())!=(1004,1008)
            or Path.cwd().resolve()!=Path(ROOT) or Path(sys.executable).resolve()!=Path(PYTHON).resolve()
            or any(Path(m.__file__).resolve()!=Path(SNAPSHOT/(m.__name__+".py")) for m in (owners,sources))
            or Path(__file__).resolve()!=Path(SNAPSHOT/(NAME+".py"))
            or dict(python=sys.version.split()[0],numpy=np.__version__,scipy=scipy.__version__)!=RUNTIME
            or any(os.environ.get(k)!="1" for k in ("OMP_NUM_THREADS","OPENBLAS_NUM_THREADS","MKL_NUM_THREADS"))
            or target.exists()):
        raise RuntimeError("wrong compute context or occupied placement pilot")
    available = next(int(s.split()[1]) for s in Path("/proc/meminfo").read_text().splitlines() if s.startswith("MemAvailable:"))
    if available<4096*1024 or not os.sched_getaffinity(0):
        raise RuntimeError("insufficient CPU or memory")
    resource.setrlimit(resource.RLIMIT_AS,(4096*1024**2,)*2)
    started = time.monotonic()
    report = publish(task,node,sources.load_modules(),started)
    print(json.dumps(dict(state=STATE,task_id=task,new_predictions=report["new_predictions"])), flush=True)


if __name__=="__main__":
    main()
