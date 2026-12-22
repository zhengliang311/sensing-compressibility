"""EEA L0: one deterministic control and budget, fixed full-training graph.

The caller must supply the accepted t46058 report. Four training years are
scoring blocks, not refitted leave-year-out models. No validation inputs.
"""
from copy import copy
import importlib.util
import math
from pathlib import Path, PurePosixPath
from types import SimpleNamespace

import numpy as np


NAME = "stage2_eea_controls_calibration_20261213_r1"
ROOT = PurePosixPath("/home/zhengliang01/scheduleurm_work/sensing-compressibility-stage2-formal-20260912-r2")
CASE, TASK = "eea_l0", "t46058"
PROFILE = "stage2_eea_cross_pattern_worker_20261213_r1"
ADAPTER = "stage2_eea_cross_placement_patterns_20261213_r1"
PROFILE_DIR = ROOT/"data"/PROFILE/CASE/"deterministic"
CAL = "stage2_eea_train_only_tikhonov_calibration_20261125_r1"
PLACEMENT = "stage2_eea_webtris_training_placement_ids_20261115_r1"
CONTROL = ("physical_degree","spatial_coverage","physical_only_QR")
GRID = (3,7,15,22,29,44,52,73,77,102,103,129)
FIRST = ("physical_degree",52)
ARM_COSTS = (286146,258825,267463)
LAMBDAS = (1e-4,1e-3,1e-2,1e-1,1.,10.,100.)


def source_inputs(calibration):
    """Original training declaration plus the installed control-order and mask bindings."""
    rows = calibration.source_inputs()
    code = ROOT/"code_snapshots"
    for key,path,n in (
            ("pattern_adapter",code/PROFILE/(ADAPTER+".py"),7355),
            ("availability_source",code/"stage2_eea_remaining_availability_20261125_r1/stage2_eea_remaining_availability_20261125_r1.py",12719),
            ("order_binder_source",code/"stage2_eea_webtris_matched_placement_scoring_20261117_r1/stage2_eea_webtris_matched_placement_scoring_20261117_r1.py",22333),
            ("original_calibration_source",code/CAL/(CAL+".py"),13513),
            ("original_calibration_config",code/CAL/(CAL+".json"),2558)):
        rows[key] = dict(path=str(path),max_bytes=n,existing_observed_size=n)
    placement = ROOT/"data"/PLACEMENT/CASE
    for key,path,limit in (("placement_complete",placement/"complete.json",32768),
                           ("placement_orders",placement/"placement_orders.json",524288),
                           ("profile_complete",PROFILE_DIR/"complete.json",32768),
                           ("years",PROFILE_DIR/"years.json",131072),
                           ("costs",PROFILE_DIR/"costs.json",32768)):
        rows[key] = dict(path=str(path),max_bytes=limit)
    return rows


def load_modules():
    path = ROOT/"code_snapshots"/PROFILE/(ADAPTER+".py")
    loader = importlib.util.spec_from_file_location(ADAPTER,str(path))
    patterns = importlib.util.module_from_spec(loader)
    loader.loader.exec_module(patterns)
    availability,binder = patterns.modules()
    cal,training,core = availability.load_modules()
    sources = source_inputs(cal)
    settings = binder.CASES[CASE]
    if (any(str(Path(module.__file__).resolve())!=sources[key]["path"] for key,module in (
            ("availability_source",availability),("order_binder_source",binder),("original_calibration_source",cal),
            ("training_binding_source",training),("mathematical_core",core)))
            or binder.DETERMINISTIC!=(patterns.PRIMARY,*CONTROL) or cal.BUDGETS!=GRID or cal.LAMBDAS!=LAMBDAS
            or (settings["placement_task"],settings["graph_task"],settings["fit_task"],settings["primary_task"])
            !=("t30979","t7273","t30920","t30944")
            or (core.TIKHONOV_SOLVE_BACKWARD_ERROR_MAX,core.TIKHONOV_RIDGE)!=(1e-9,1e-10)
            or binder.read_json(sources["original_calibration_config"]["path"],2558)!=cal.binding_definition()):
        raise ValueError("old EEA training or matched placement interface differs")
    return SimpleNamespace(patterns=patterns,binder=binder,calibration=cal,training=training,core=core)


def bind_costs(patterns,report,years,costs):
    """Resolve actual per-coordinate work from the stored profile, not from annual maxima."""
    coords = [(arm,k) for arm in CONTROL for k in GRID]
    if ((report["schema"],report["scheduler_task_id"],report["case"],report["shard"],report["node"],
         report["placement_task"],report["eligible_seven_lambda_factorizations"],report["within_mask_limits"],
         report["blocked"],report["validation_or_future_read"])!=
            (PROFILE,TASK,CASE,"deterministic","node003","t30979",sum(ARM_COSTS),36,0,False)
            or [(r["order_name"],r["budget"]) for r in costs]!=coords
            or [(r["order_name"],r["budget"],r["year"]) for r in years]!=
               [(a,k,y) for a,k in coords for y,_,_ in patterns.BLOCKS]):
        raise ValueError("expected all 36 t46058 controls and 144 annual cells in order")
    result = {}
    for i,(arm,k) in enumerate(coords):
        block,charge = years[4*i:4*i+4],costs[i]
        annual = [r["unretained_scored_count"] for r in block]
        peak = max(r["availability_patterns"] for r in block)
        count = 7*sum(r["availability_patterns"]-int(r["empty_input_rows"]>0) for r in block)
        if (any(r["selected_observed_count"]+n!=total or n<=0 or not 1<=r["availability_patterns"]<=4096
                for r,n,total in zip(block,annual,patterns.YEAR_COUNTS,strict=True))
                or peak!=report["by_order"][i//12]["maximum_patterns"][i%12]
                or (charge["maximum_year_patterns"],charge["pooled_unretained_scored_count"],
                    charge["seven_lambda_factorization_coordinates"],charge["within_all_year_limits"])!=
                   (peak,sum(annual),count,True)):
            raise ValueError("annual targets, peak masks or nonempty factorization cost differs")
        result[arm,k] = dict(order_name=arm,budget=k,annual_counts=annual,maximum_year_patterns=peak,
                             seven_lambda_factorization_coordinates=count)
    for arm,total in zip(CONTROL,ARM_COSTS,strict=True):
        if sum(result[arm,k]["seven_lambda_factorization_coordinates"] for k in GRID)!=total:
            raise ValueError("arm cost differs from accepted t46058")
    return result


def read_inputs(modules,accepted_profile):
    """Training-only compute-node reader. Never use the matched scoring module's service inputs."""
    import scipy.sparse as sp
    cal = modules.calibration
    sources = source_inputs(cal)
    def read(key):
        ref = sources[key]
        return modules.binder.read_json(ref["path"],ref["max_bytes"])
    if read("profile_complete")!=accepted_profile:
        raise ValueError("not the accepted mask profile")
    costs = bind_costs(modules.patterns,accepted_profile,read("years"),read("costs"))
    context = cal.read_context(modules.core,modules.training,np=np,sp=sp)
    sentinels = np.load(sources["sentinels"]["path"],mmap_mode="r",allow_pickle=False)
    rankings = modules.patterns.bind_rankings(modules.binder,context.complete_ranking,context.node_ids,sentinels,
                                             read("placement_complete"),read("placement_orders"))
    return context,rankings,costs


def check_curve(result,counts):
    rows = result["curve_rows"]
    if (result["lambda_coordinates"]!=7 or result["training_block_coordinates"]!=28
            or [r[0] for r in rows]!=list(LAMBDAS)):
        raise ValueError("seven lambdas and four training blocks required")
    for r in rows:
        total = 0.
        for s in r[5:12:2]:
            total += s
        if (len(r)!=13 or r[4:12:2]!=counts or r[1]!=sum(counts)
                or any(not math.isfinite(x) or x<0 for x in r[5:12:2])
                or not math.isfinite(total) or r[2]!=total or r[3]!=total/r[1] or not 0<=r[12]<=1e-9):
            raise ValueError("annual targets, pooled losses or solve residual differ")
    if result["selected_lambda"]!=min(rows,key=lambda r:(r[3],r[0]))[0]:
        raise ValueError("lambda not selected by pooled MSE and smaller-lambda tie rule")


def calibrate(modules,context,rankings,costs,order,budget):
    if order not in CONTROL or budget not in GRID:
        raise ValueError("only the three deterministic EEA controls are eligible")
    coordinate = costs[order,budget]
    fit = copy(context)
    fit.complete_ranking = rankings[order]
    if ((coordinate["order_name"],coordinate["budget"])!=(order,budget)
            or not np.array_equal(fit.complete_ranking[131:],context.complete_ranking[131:])
            or not np.array_equal(np.sort(fit.complete_ranking[:131]),np.sort(context.complete_ranking[:131]))):
        raise ValueError("control, candidate permutation or sentinel tail differs")
    result = modules.calibration.calibrate_budget(fit,budget,core=modules.core)
    check_curve(result,coordinate["annual_counts"])
    selected = fit.complete_ranking[:budget]
    return dict(**result,order_name=order,profile_task=TASK,placement_task="t30979",
                selected_rows=selected.tolist(),selected_physical_ids=fit.node_ids[selected].tolist(),
                fixed_sentinel_rows=np.sort(fit.complete_ranking[131:]).tolist(),training_profile=coordinate,
                validation_or_future_read=False,independent_generalization_evidence=False)
