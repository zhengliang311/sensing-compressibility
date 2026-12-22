"""Scheduleurm training controls, power comparisons and EEA validation mask checks."""
import argparse
import base64
import json
import os
from pathlib import Path
import re
import shlex
import subprocess
import sys
import time

sys.path.insert(0,str(Path(__file__).resolve().parent))
import stage2_eea_cross_pattern_worker_20261213_r1 as eea
import stage2_eea_controls_calibration_worker_20261213_r1 as degree
import stage2_eea_controls_remaining_worker_20261213_r1 as remaining
import stage2_eea_controls_join_worker_20261213_r1 as eea_join
import stage2_eea_control_mask_worker_20261213_r1 as eea_mask
import stage2_three_mature_retained_service_20261112_r1 as eea_service
import stage2_eea_train_only_tikhonov_calibration_20261125_r1 as original_calibration
import stage2_eea_remaining_availability_20261125_r1 as availability
import stage2_simbench_l0_placement_worker_20261213_r1 as simbench
import stage2_simbench_l0_degree_worker_20261213_r1 as sim_degree
import stage2_simbench_l0_contrast_worker_20261213_r1 as sim_contrast
import stage2_simbench_l0_time_stability_worker_20261213_r1 as sim_time
import stage2_simbench_l0_bus_contribution_worker_20261213_r1 as sim_bus
import stage2_tamu_load_placement_topology_worker_20261213_r1 as tamu
import stage2_tamu_load_electrical_order_worker_20261213_r1 as tamu_order
import stage2_tamu_load_placement_worker_20261213_r1 as tamu_positions
import stage2_tamu_load_position_pilot_worker_20261213_r1 as tamu_pilot
import stage2_tamu_load_position_remaining_worker_20261213_r1 as tamu_remaining
import stage2_simbench_l0_retained_service_20261114_r1 as sim_service
import stage2_webtris_m25_training_support_worker_20261213_r1 as m25
import stage2_webtris_m25_training_gain_worker_20261213_r1 as m25_gain
import stage2_webtris_m25_same_time_worker_20261213_r1 as m25_time
import stage2_webtris_raw_training_mean_20261111_r1 as m25_raw
import submit_sensing_v3_operational_folds_once_20261213_r1 as c

prior, read, access, records = c.original.prior, c.read, c.access, c.records
CASES = {eea.CASE:eea,simbench.CASE:simbench,m25.CASE:m25,"eea_calibration":degree}
GROUPS = {eea:tuple(eea.GROUPS),simbench:("placement",),m25:("support",),degree:(degree.SHARD,)}
CASES["simbench_degree"] = sim_degree
GROUPS[sim_degree] = ("physical_degree",)
CASES["simbench_contrast"] = sim_contrast
GROUPS[sim_contrast] = (sim_contrast.GROUP,)
CASES["tamu_topology"] = tamu
GROUPS[tamu] = (tamu.GROUP,)
CASES["tamu_order"] = tamu_order
GROUPS[tamu_order] = (tamu_order.GROUP,)
CASES["tamu_positions"] = tamu_positions
GROUPS[tamu_positions] = (tamu_positions.GROUP,)
CASES["tamu_pilot"] = tamu_pilot
GROUPS[tamu_pilot] = (tamu_pilot.GROUP,)
CASES["tamu_remaining"] = tamu_remaining
GROUPS[tamu_remaining] = tuple(tamu_remaining.GROUPS)
CASES["simbench_time"] = sim_time
GROUPS[sim_time] = (sim_time.GROUP,)
CASES["simbench_bus"] = sim_bus
GROUPS[sim_bus] = (sim_bus.GROUP,)
CASES["eea_remaining"] = remaining
GROUPS[remaining] = tuple(remaining.GROUPS)
CASES["eea_join"] = eea_join
GROUPS[eea_join] = (eea_join.GROUP,)
CASES["eea_mask"] = eea_mask
GROUPS[eea_mask] = (eea_mask.GROUP,)
JOIN_DECISIONS = "logs/stage2_eea_controls_join_decisions_20261213_r1.json"
CASES["m25_gain"] = m25_gain
GROUPS[m25_gain] = ("training_gain",)
CASES["m25_time"] = m25_time
GROUPS[m25_time] = (m25_time.GROUP,)
# 16 full prediction arrays (873496064 bytes), plus NPY headers, site scores and ledger.
SIM_OUTPUT_MIN = 1024**3
SIM_RAM_FAMILY = "sensing-compressibility/simbench-l0/physical-degree-validation-4g"
POINT_RAM_FAMILY = "sensing-compressibility/simbench-l0/degree-point-comparison-4g"
TIME_RAM_FAMILY = "sensing-compressibility/simbench-l0/degree-time-stability-4g"
VALIDATION_RAM = {sim_degree:SIM_RAM_FAMILY,sim_contrast:POINT_RAM_FAMILY,sim_time:TIME_RAM_FAMILY,
                  tamu_pilot:"sensing-compressibility/tamu-load-l0/position-k0023-validation-4g",
                  tamu_remaining:"sensing-compressibility/tamu-load-l0/position-pairs-validation-4g",
                  sim_bus:"sensing-compressibility/simbench-l0/degree-bus-contribution-4g",
                  eea_mask:"sensing-compressibility/eea-l0/control-annual-masks-4g"}
SIM_MAIN = "logs/sensing_epa_simbench_terminal_acceptance_20261115_r1.json"
SIM_INDEPENDENT = "logs/stage2_simbench_l0_retained_service_20261114_r1_terminal_independent_acceptance_20261115_r1.json"
SOURCE = "source"
CTRL = "scripts/revision/"+Path(__file__).name


def path(w, group, label):
    return c.LOCAL/"logs"/f"{w.NAME}.{group}.{label}.json"


def save(w,group,label,record):
    with path(w,group,label).open("x",encoding="utf-8") as out:
        json.dump(record,out,allow_nan=False,sort_keys=True)
        out.write("\n")


def algorithm(w):
    return {eea:eea.patterns,simbench:simbench.sim,m25:m25.support,degree:degree.calibration,
            sim_degree:sim_degree.degree,sim_contrast:sim_contrast.contrast,
            remaining:remaining.plan,m25_gain:m25_gain.gain,tamu:tamu.paths,
            sim_time:sim_time.analysis,tamu_order:tamu_order.order,m25_time:m25_time.analysis,
            sim_bus:sim_bus.analysis,
            tamu_positions:tamu_positions.placement,
            tamu_pilot:tamu_pilot.owners,
            tamu_remaining:tamu_remaining.panel,
            eea_join:eea_join.join,eea_mask:eea_mask.panel}[w]


def reviewed(w):
    adapter = Path(algorithm(w).__file__).stem
    modules=[(w.NAME,"worker"),(adapter,"module")]
    if w is tamu_pilot:
        modules.append((w.sources.__name__,"module"))
    for name,role in modules:
        review=read("logs/"+name+"_independent_review.json")
        if review["independent"]!="PASS" or review[role]!="scripts/revision/"+name+".py":
            raise ValueError("original module review required")
    name = Path(CTRL).stem + {m25:"_m25",degree:"_degree",sim_degree:"_simbench_degree",
                              remaining:"_eea_remaining",m25_gain:"_m25_gain",sim_contrast:"_simbench_contrast",
                              tamu:"_tamu_topology",tamu_order:"_tamu_order",sim_time:"_simbench_time",
                              sim_bus:"_simbench_bus",
                              tamu_positions:"_tamu_positions",
                              tamu_pilot:"_tamu_pilot",
                              tamu_remaining:"_tamu_remaining",
                              m25_time:"_m25_time",eea_join:"_eea_join_size_delta",eea_mask:"_eea_mask"}.get(w,"")
    review = read("logs/"+name+"_independent_review.json")
    tests = read("logs/"+name+"_tests.json")
    if (review["independent"]!="PASS" or review["controller"]!=CTRL or w.NAME not in review["workers"]
            or tests["python_exit"]!=0 or tests["main"]!="PASS" or tests["controller"]!=CTRL):
        raise ValueError("controller review and tests required")
    if w is remaining:
        base="logs/"+Path(CTRL).stem+"_eea_prefix"
        fix=read(base+"_independent_review.json")
        tested=read(base+"_tests.json")
        if (fix["controller"],fix["independent"],tested["controller"],tested["main"],tested["python_exit"])!=(
                CTRL,"PASS",CTRL,"PASS",0):
            raise ValueError("EEA prefix review and tests required")


def require_simbench_degree():
    """Use the actual historical verdicts, not the unaccepted producer state or metric direction."""
    d=sim_degree.degree
    original="logs/"+d.PLACEMENT+"_originals/simbench_l0/placement/complete.json"
    first=read(path(simbench,"placement","first_copy"))
    if ((first["task_id"],first["node"],first["original"],first["original_bytes"])!=("t46059","node001",original,6337)
            or first["original_exit_code"]!=0 or first["original_exit_token_matches"] is not True
            or first["first_copy_bytes_compared"] is not True):
        raise ValueError("original t46059 first copy required")
    for role in ("main","independent"):
        row=read(path(simbench,"placement",role))
        if (row[role],row["task_id"],row["node"],row["group"],row["original"])!=(
                "PASS_TRAINING_PLACEMENTS_ONLY","t46059","node001","placement",original):
            raise ValueError("both t46059 placement decisions required")
        if role=="main":
            train=row["training"]
            if ((train["partition"],train["budgets"],train["usable_orders"],train["held"]["physical_only_QR"])!=
                    ("t30949",d.BUDGETS,[d.PRIMARY,d.DEGREE],"HOLD_K_CUTS_COMPLETE_EIGENSPACE")):
                raise ValueError("fixed degree order or QR hold differs")
    accepted=read(SIM_MAIN)
    main=accepted[d.CASE]
    other=read(SIM_INDEPENDENT)
    service="logs/"+d.SERVICE+"_originals/complete.json"
    if (accepted["state"]!="THREE_ORIGINAL_EXIT_ZERO_LIMITED_RESULTS_QUALIFIED_WITH_EPA_L2_PHYSICAL_QR_UNAVAILABLE"
            or (main["task_id"],main["node"],main["original"],main["independent"],main["original_summary_bytes"],
                main["training_fit"],main["fixed_partition"],main["budget_count"],main["view_coordinates"])!=
               ("t30954","node002",service,SIM_INDEPENDENT,26558,"t30930","t30949",16,48)
            or (other["independent"],other["task_id"],other["node"],other["case"],other["original"])!=
               ("PASS","t30954","node002",d.CASE,service)
            or other["scientific_acceptance"] is not True
            or other["acceptance_scope"]!="FIXED_GUIDANCE_SAMPLE_LMMSE_VALIDATION_POINT_CURVE_ONLY"
            or other["fixed_case"]["budgets"]!=d.BUDGETS):
        raise ValueError("both t30954 validation point curve decisions required")


def require_simbench_contrast():
    require_simbench_degree()
    group = "physical_degree"
    original = f"logs/{sim_degree.NAME}_originals/simbench_l0/{group}/complete.json"
    first = read(path(sim_degree,group,"first_copy"))
    fields = ("task_id","node","original","original_bytes","original_exit_code")
    identity = ("t46071","node005",original,27203,0)
    if (tuple(first[k] for k in fields)!=identity or first["original_exit_token_matches"] is not True
            or first["first_copy_bytes_compared"] is not True):
        raise ValueError("original t46071 first copy required")
    for role in ("main","independent"):
        row = read(f"logs/stage2_simbench_t46071_control_{role}_acceptance_20261213_1449_r1.json")
        if (tuple(row[k] for k in fields)!=identity or row[role]!="PASS_CONTROL_CURVE_ONLY"
                or row["group"]!=group or row["budgets"]!=sim_contrast.BUDGETS or row["aliases"]!=[]
                or row["new_predictions"]!=16 or row["future_read"] is not False):
            raise ValueError("both t46071 control curve decisions required")


def require_tamu_topology():
    """Transfer provenance, full training graph and fixed training partition, not a load curve."""
    upload = "stage1b_tamu_load_source_stream_upload_20261018_r1"
    transfer = read(f"logs/{upload}.disposition.json")
    publication = transfer["publication"]
    sizes = {r["relative_path"]:r["bytes"] for r in read(f"logs/{upload}.intent.json")["files"]}
    if ((transfer["state"],transfer["owner"],transfer["destination"],transfer["files_sent"],transfer["payload_bytes_sent"])!=
            ("TAMU_EXISTING_SOURCE_STREAM_TRANSFER_AND_HEADER_CONFIRMED_ONLY",upload,str(tamu.RAW),3,107115910)
            or (publication["state"],publication["target"])!=("TAMU_EXISTING_LOAD_SOURCE_TRANSFER_COMPLETE",str(tamu.RAW))
            or publication["destination_readback_digests_match"] is not True or publication["complete_published_last"] is not True
            or (sizes["bus.csv"],sizes["branch.csv"])!=(145710,266519)):
        raise ValueError("original bus and branch transfer required")
    main = read("logs/stage1b_tamu_load_training_graph_scientific_acceptance_20261019_r1.json")
    graph_ref = "logs/stage1b_tamu_load_training_graph_independent_qualification_20261019_r1.json"
    other = read(graph_ref)
    settings = other["common_settings"]
    if ((main["main_disposition"],main["original_node"],main["original_exit_codes"],main["independent_qualification"])
            !=("PASS","node006",[0,0,0],graph_ref)
            or (other["verdict"],other["original_compute_node"])!=
               ("PASS_THREE_TAMU_FITTING_GRAPHS_AND_PHYSICAL_NODE_BASES_ONLY","node006")
            or other["original_exit_identity_matches"] is not True
            or (settings["physical_retained_buses"],settings["electrical_topology_buses_including_intermediates"],
                settings["physical_distance"])!=(1125,2000,"BR_X_shortest_path_with_parallel_impedance_and_fixed_sigma0.5_k4")):
        raise ValueError("both original TAMU graph decisions required")
    for decision in (main,other):
        graph, = [r for r in decision["graphs"] if r["view"]=="full_training"]
        if (graph["task_id"],graph["fitting_rows"],graph["K_op"])!=("t10578",4368,951):
            raise ValueError("original full-training TAMU axis required")
    base = "logs/"+tamu.IDS
    main = read(base+"_terminal_acceptance.json")
    if main["independent"]!=base+"_terminal_independent_qualification.json" or main["future_read"] is not False:
        raise ValueError("wrong partition acceptance")
    other = read(main["independent"])
    for role,decision,capture,partitions in (("main",main,main,main["partitions"]),
            ("independent",other,other["new_original_capture"],other["accepted_partitions"])):
        p, = [row for row in partitions if row["case"]==tamu.CASE]
        if ((decision[role],decision["task_id"],decision["node"],decision["original"])!=
                ("PASS_FIXED_RANDOM_SENTINEL_PARTITIONS_ONLY","t30932","node003",base+"_originals/complete.json")
                or (capture["original_exit_code"],capture["original_bytes"])!=(0,9136)
                or capture["original_exit_token_matches"] is not True
                or (p["N"],p["candidate_capacity"],p["seed_sequence"])!=(1125,1012,[20261111,103,0])
                or (role=="main" and (p["unique_sentinel_ids"],p["original_budget_count"],p["maximum_budget"])!=(113,11,951))
                or (role=="independent" and (p["ranking_task"],p["K_op"],p["sentinels"])!=("t11470",951,113))):
            raise ValueError("original TAMU fixed panel required")


def require_tamu_pilot():
    """The accepted four training orders and the separately accepted original validation curve."""
    require_power_source(tamu_positions)
    p=tamu_positions
    orig=f"logs/{p.NAME}_originals/{p.CASE}/{p.GROUP}/complete.json"
    first=read(path(p,p.GROUP,"first_copy"))
    main,other=(read(f"logs/stage2_tamu_positions_t46114_{role}_acceptance_20261213_1649_r1.json")
                for role in ("main","independent"))
    if (any((r["task_id"],r["node"],r["original"],r["original_bytes"],r["original_exit_code"])!=
            ("t46114","node001",orig,7026,0) for r in (first,main,other))
            or first["original_exit_token_matches"] is not True or first["first_copy_bytes_compared"] is not True
            or (main["main"],other["independent"])!=("PASS_FIXED_TRAINING_POSITIONS_ONLY",)*2
            or any(r["budgets"]!=p.placement.BUDGETS or r["physical_qr_available"] is not True
                   or r["validation_or_future_read"] is not False for r in (main,other))
            or main["order_names"]!=p.placement.BASE+[p.placement.QR] or main["sentinel_overlap"]!=0
            or (main["electrical_prefix_matches"],main["coverage_task"])!=(11,"t46111")):
        raise ValueError("both t46114 training positions decisions required")
    summary=read("logs/sensing_stage2_tamu_webtris_terminal_acceptance_20261113_r1.json")
    primary=summary[p.CASE]
    verdict="logs/stage2_three_mature_retained_service_tamu_load_l0_20261113_r1_independent_acceptance.json"
    reviewed_primary=read(verdict)
    source=f"logs/{eea_service.NAME}_originals/{p.CASE}/complete.json"
    prior_copy=reviewed_primary["terminal_and_copy"]
    scope=reviewed_primary["accepted_scope"]
    if (summary["main"]!="PASS_COMPLETE_REPORTED_POINT_RESULTS_NOT_UNIVERSAL_SERVICE_SUCCESS"
            or summary["future_observations_read"] is not False or primary["independent_acceptance"]!=verdict
            or any((r["task_id"],r["node"],r["original"],r["independent"])!=("t30946","node001",source,"PASS")
                   for r in (primary,reviewed_primary))
            or (primary["scheduler_exit_code"],primary["original_bytes"],primary["own_training_fit"],
                primary["partition"],primary["validation_rows"],primary["unit"])!=(0,18030,"t30922","t30932",2208,"MW")
            or (prior_copy["original_worker_exit"],prior_copy["original_bytes"])!=(0,18030)
            or prior_copy["original_exit_token_matches"] is not True
            or prior_copy["first_copy_byte_comparison_recorded_by_collector"] is not True
            or (scope["method"],scope["fit_task"],scope["partition_task"])!=("sample_lmmse","t30922","t30932")
            or primary["observed_truth_counts"]!={"all_network":2484000,"fixed_sentinel":249504}
            or any(r["budgets"]!=p.placement.BUDGETS for r in (primary,scope))):
        raise ValueError("original t30946 point curve and counts required")
    design="logs/stage2_tamu_load_position_daily_pairing_20261213_1649_r1"
    decision=read(design+"_independent_review.json")
    if (decision["independent"],decision["design"])!=("PASS",design+".json"):
        raise ValueError("reviewed TAMU daily pairing required")


def require_tamu_remaining():
    require_tamu_pilot()
    p=tamu_pilot
    orig=f"logs/{p.NAME}_originals/{p.CASE}/{p.GROUP}/complete.json"
    first=read(path(p,p.GROUP,"first_copy"))
    main,other=(read(f"logs/stage2_tamu_position_t46115_{role}_acceptance_20261213_1719_r1.json")
                for role in ("main","independent"))
    if (any((r["task_id"],r["node"],r["original"],r["original_bytes"],r["original_exit_code"])!=
            ("t46115","node005",orig,7441,0) for r in (first,main,other))
            or first["original_exit_token_matches"] is not True or first["first_copy_bytes_compared"] is not True
            or (main["main"],other["independent"])!=("PASS_TAMU_23_BUS_DAILY_MATCHED_POINTS_ONLY",)*2
            or any((r["placement_task"],r["primary_task"],r["fit_task"],r["group"],r["budget"])!=
                   ("t46114","t30946","t30922",p.GROUP,23) or r["future_read"] is not False
                   or (r["days"],r["day_n"],r["point_n"])!=(92,[27000,2712],[2484000,249504])
                   or r["new_predictions"]!=3 or r["aliases"]!={} for r in (main,other))):
        raise ValueError("both t46115 daily and owner decisions required")
    return first["original_bytes"]


def require_power_source(w):
    """Bind the actual graph or paired validation result, irrespective of effect direction."""
    if w is tamu_pilot:
        return require_tamu_pilot()
    if w is tamu_positions:
        require_power_source(tamu_order)
        orig=f"logs/{tamu_order.NAME}_originals/{tamu_order.CASE}/{tamu_order.GROUP}/complete.json"
        first=read(path(tamu_order,tamu_order.GROUP,"first_copy"))
        main,other=(read(f"logs/stage2_tamu_t46111_order_{role}_acceptance_20261213_1649_r1.json")
                    for role in ("main","independent"))
        if (any((r["task_id"],r["node"],r["original"],r["original_bytes"],r["original_exit_code"])!=
                ("t46111","node002",orig,2612,0) for r in (first,main,other))
                or first["original_exit_token_matches"] is not True or first["first_copy_bytes_compared"] is not True
                or (main["main"],other["independent"])!=("PASS_ELECTRICAL_COVERAGE_ORDER_ONLY",)*2
                or any(r["budgets"]!=w.placement.BUDGETS or r["target_count"]!=1125 or r["fixed_sentinels"]!=113
                       for r in (main,other))
                or (main["unique_bus_ids"],main["overlap"],main["validation_or_future_read"])!=(1012,0,False)
                or (other["K"],other["distinct_physical_ids"],other["sentinel_overlap"])!=(951,1012,0)
                or other["order_filename"]!=tamu_order.ORDER_FILE):
            raise ValueError("accepted t46111 electrical order required")
        return
    if w is sim_bus:
        require_power_source(sim_time)
        orig=f"logs/{sim_time.NAME}_originals/{sim_time.CASE}/{sim_time.GROUP}/complete.json"
        first=read(path(sim_time,sim_time.GROUP,"first_copy"))
        main,other=(read(f"logs/stage2_simbench_time_t46110_{role}_acceptance_20261213_1619_r1.json")
                    for role in ("main","independent"))
        if (any((r["task_id"],r["node"],r["original"],r["original_bytes"],r["original_exit_code"])!=
                ("t46110","node001",orig,11968,0) for r in (first,main,other))
                or first["original_exit_token_matches"] is not True or first["first_copy_bytes_compared"] is not True
                or (main["main"],other["independent"])!=("PASS_RETROSPECTIVE_SEGMENT_STABILITY_ONLY",)*2
                or main["sources"]!=dict(degree="t46071",placement="t46059",points="t46076",
                                          primary="t30954",sentinel_complete="t30949")
                or (main["expected_cells"],main["omissions_checked"],main["future_read"])!=(32,192,False)
                or other["segment_rows"]!=[672]*5+[154]):
            raise ValueError("accepted t46110 paired segments required")
        return
    if w is tamu_order:
        require_tamu_topology()
        source,task,node,size=tamu,"t46079","node002",1745
        name="stage2_tamu_t46079_topology"
        decisions=("PASS_TOPOLOGY_REACHABILITY_ONLY",)*2
    elif w is sim_time:
        require_simbench_contrast()
        source,task,node,size=sim_contrast,"t46076","node001",9625
        name="stage2_simbench_t46076_contrast"
        decisions=("PASS_SIMBENCH_MATCHED_POINT_CONTRASTS_ONLY","PASS_POSITION_POINT_CONTRASTS_ONLY")
    else:
        raise ValueError("unknown power comparison")
    orig=f"logs/{source.NAME}_originals/{source.CASE}/{source.GROUP}/complete.json"
    first=read(path(source,source.GROUP,"first_copy"))
    main,other=(read(f"logs/{name}_{role}_acceptance_20261213_1519_r1.json") for role in ("main","independent"))
    if (any((r["task_id"],r["node"],r["original"],r["original_bytes"],r["original_exit_code"])!=
            (task,node,orig,size,0) for r in (first,main,other))
            or first["original_exit_token_matches"] is not True or first["first_copy_bytes_compared"] is not True
            or (main["main"],other["independent"])!=decisions):
        raise ValueError("both "+task+" original decisions required")
    if w is tamu_order:
        if (any(r["topology"]["path_status"]!="ALL_TARGET_PATHS_STORED" or r["validation_or_future_read"] is not False
                for r in (main,other)) or main["topology"]["artifact"]!=w.ARTIFACT
                or other["declared_artifact"]!=w.ARTIFACT or main["budgets"]!=w.BUDGETS):
            raise ValueError("accepted TAMU distances required")
    elif (main["source_tasks"]!=["t30954","t46071","t46059","t30949","t30930"]
            or (main["paired_points"],main["distinct_physical_sets"],other["budgets"])!=(32,16,w.analysis.BUDGETS)
            or any(r["future_read"] is not False for r in (main,other))):
        raise ValueError("accepted SimBench point contrasts required")


def require_pilot(w,group):
    if w not in (eea,degree) or group=="deterministic":
        return
    pilot = "deterministic"
    receipt = read(path(eea,pilot,"receipt"))
    first = read(path(eea,pilot,"first_copy"))
    if (not first["first_copy_bytes_compared"] or not first["original_exit_token_matches"]
            or first["original_exit_code"]!=0 or first["task_id"]!=receipt["task_id"] or first["node"]!=receipt["node"]):
        raise ValueError("first deterministic mask result required")
    decisions = {}
    for role in ("main","independent"):
        decision=read(path(eea,pilot,role))
        if (decision[role]!="PASS_TRAINING_MASK_PROFILE_ONLY" or decision["task_id"]!=receipt["task_id"]
                or decision["original"]!=first["original"] or decision["group"]!=pilot):
            raise ValueError("deterministic mask decisions required before EEA controls")
        decisions[role]=decision
    if w is degree:
        if first["original"]!=degree.ORIGINAL:
            raise ValueError("wrong EEA profile")
        return degree.binding(read(degree.ORIGINAL),**decisions)


def require_gain_inputs():
    """Same original fit and training week partition; no validation labels."""
    fit=read("logs/stage2_three_mature_train_only_covariance_terminal_acceptance_20261110_r1.json")
    if (fit["state"]!="ACCEPTED_THREE_OWN_TRAINING_COVARIANCE_FITS_ONLY" or fit["main"]!="PASS"
            or fit["independent"]!="logs/stage2_three_mature_train_only_covariance_20261110_r1_terminal_independent_qualification.json"
            or fit["validation_or_future_read"] is not False):
        raise ValueError("original M25 training fit acceptance absent")
    other=read(fit["independent"])
    if other["independent"]!="PASS":
        raise ValueError("independent training fit decision required")
    for verdict,axis in ((fit,"physical_nodes"),(other,"N")):
        row,=[r for r in verdict["cases"] if r["case"]==m25_gain.CASE]
        if ((row["task_id"],row["node"],row["original_exit_code"],row["first_copy_bytes"],row["training_rows"],
                row[axis],row["observed_training_cells"])!=("t30921","node002",0,6502,4032,743,2981017)
                or row["model_coordinate"]!="filled_log1p_volume_minus_fitting_observed_mean"):
            raise ValueError("original M25 training fit differs")
        if verdict is other and (row["independent"]!="PASS" or not row["original_exit_token_matches"]
                or not row["first_copy_bytes_compared_record"]):
            raise ValueError("t30921 original exit/first copy missing")
    first=read(path(m25,"support","first_copy"))
    expected="logs/"+m25.NAME+"_originals/webtris_l0/support/complete.json"
    if ((first["task_id"],first["node"],first["original_bytes"],first["original_exit_code"],first["original"])
            !=("t46062","node003",8484,0,expected) or not first["original_exit_token_matches"]
            or not first["first_copy_bytes_compared"]):
        raise ValueError("M25 training support first copy required")
    for role in ("main","independent"):
        result=read(path(m25,"support",role))
        counts=result["training"] if role=="main" else result
        if ((result[role],result["task_id"],result["node"],result["group"],result["original"],result["original_exit_code"])
                !=("PASS_TRAINING_SUPPORT_ONLY","t46062","node003","support",expected,0)
                or counts["nonempty_patterns_by_budget"]!=m25_gain.gain.COST):
            raise ValueError("accepted t46062 training patterns required")


def require_m25_rows():
    require_gain_inputs()
    original=f"logs/{m25_gain.NAME}_originals/webtris_l0/training_gain/complete.json"
    first=read(path(m25_gain,"training_gain","first_copy"))
    main,other=(read(f"logs/stage2_webtris_t46075_gain_{role}_acceptance_20261213_1519_r1.json")
                for role in ("main","independent"))
    if (any((r["task_id"],r["node"],r["original"],r["original_bytes"],r["original_exit_code"])!=
            ("t46075","node002",original,15988,0) for r in (first,main,other))
            or first["original_exit_token_matches"] is not True or first["first_copy_bytes_compared"] is not True
            or main["main"]!="PASS_TRAINING_SENSITIVITY_ONLY" or other["independent"]!="PASS_TRAINING_GAIN_ONLY"
            or main["validation_or_future_read"] is not False or other["target"]!="5622"
            or (main["nonempty_patterns"],main["weekly_cells"],other["patterns"],other["budget_weeks"])!=(1098,96,1098,96)
            or other["budgets"]!=list(m25_time.analysis.BUDGETS)):
        raise ValueError("both t46075 training decisions required")


def remaining_binding():
    first = read(path(degree,degree.SHARD,"first_copy"))
    if (first["original"]!=remaining.plan.ORIGINAL or first["task_id"]!="t46070"
            or first["node"]!="node005" or first["original_exit_code"]!=0
            or not first["first_copy_bytes_compared"] or not first["original_exit_token_matches"]):
        raise ValueError("original EEA degree calibration required")
    owners = read("logs/stage2_eea_webtris_matched_placement_pilots_20261117_r1.accepted.json")
    placement, = [item for item in owners["cases"] if item["case"]==remaining.CASE]
    profile = require_pilot(degree,degree.SHARD)["profile"]
    return remaining.binding(read(path(degree,degree.SHARD,"main")),
                             read(path(degree,degree.SHARD,"independent")),placement,profile)


def control_decisions(paths,role):
    """Both single-task verdicts and multi-task batches were produced on 13 December."""
    by_group={}
    for f in paths:
        decision=read(f)
        if decision[role]!="PASS_TRAINING_CALIBRATION_ONLY":
            raise ValueError("training decisions required")
        for d in decision.get("controls",decision.get("results",[decision])):
            group=d["group"]
            if group not in eea_join.KEYS or group in by_group or d["original_exit_code"]!=0:
                raise ValueError("unexpected, duplicate or unsuccessful EEA control")
            by_group[group]=d
    return by_group


def accepted_controls(index):
    main=control_decisions(index["main"],"main")
    other=control_decisions(index["independent"],"independent")
    if not main or main.keys()!=other.keys():
        raise ValueError("unpaired EEA control decisions")
    owners={}
    for group,m in main.items():
        source=degree if group==degree.SHARD else remaining
        first=read(path(source,group,"first_copy"))
        receipt=read(path(source,group,"receipt"))
        task,node=receipt["task_id"],receipt["node"]
        expected=f"logs/{source.NAME}_originals/{source.CASE}/{group}/complete.json"
        size=first["original_bytes"]
        if ((receipt["group"],first["task_id"],first["node"],first["original"],first["original_exit_code"])!=
                (group,task,node,expected,0) or first["original_exit_token_matches"] is not True
                or first["first_copy_bytes_compared"] is not True
                or m["selected_lambda"] not in eea_join.cal.LAMBDAS
                or any((d["task_id"],d["node"],d["original"],d["selected_lambda"])!=
                       (task,node,expected,m["selected_lambda"])
                       or d.get("original_bytes",d.get("first_copy_bytes",size))!=size for d in (m,other[group]))):
            raise ValueError("EEA control owner, original or parameter differs: "+group)
        owners[group]=[task,node,size]
    if len({v[0] for v in owners.values()})!=len(owners):
        raise ValueError("reused EEA control owner")
    return owners,{g:d["selected_lambda"] for g,d in main.items()}


def join_binding():
    owners,parameters=accepted_controls(read(JOIN_DECISIONS))
    return eea_join.binding(remaining_binding(),owners),parameters


def mask_binding():
    """The same 36 controls, with both decisions on the actual compute-node join."""
    group=eea_join.GROUP
    first=read(path(eea_join,group,"first_copy"))
    receipt=read(path(eea_join,group,"receipt"))
    task,node,n=first["task_id"],first["node"],first["original_bytes"]
    original=f"logs/{eea_join.NAME}_originals/{eea_join.CASE}/{group}/complete.json"
    if ((first["original"],first["original_exit_code"],receipt["task_id"],receipt["node"],receipt["group"])!=
            (original,0,task,node,group) or first["original_exit_token_matches"] is not True
            or first["first_copy_bytes_compared"] is not True):
        raise ValueError("original EEA training join required")
    for role in ("main","independent"):
        d=read(path(eea_join,group,role))
        if (d[role],d["task_id"],d["node"],d["original"],d["original_bytes"],d["original_exit_code"])!=(
                "PASS_DETERMINISTIC_TRAINING_JOIN_ONLY",task,node,original,n,0):
            raise ValueError("both EEA training join decisions required")
    joined=read(original)
    if (joined["scheduler_task_id"],joined["node"])!=(task,node):
        raise ValueError("EEA join owner differs")
    eea_join.check_counts(joined,receipt["control_owners"])
    if any(row["selected_lambda"]!=receipt["control_parameters"][key]
           for key,row in zip(eea_join.KEYS,joined["parameters"],strict=True)):
        raise ValueError("EEA joined calibration differs")
    return eea_mask.binding(joined,n)


def compact(obj):
    return json.dumps(obj,sort_keys=True,allow_nan=False,separators=(",",":"))


def package(w):
    files = [(Path(m.__file__).name,Path(m.__file__).read_bytes()) for m in (w,algorithm(w))]
    if w is tamu_pilot:
        src=Path(w.sources.__file__)
        files.append((src.name,src.read_bytes()))
    members = [dict(name=n,bytes=len(b)) for n,b in files]
    wire = compact([dict(r,body_b64=base64.b64encode(b).decode()) for r,(_,b) in zip(members,files)]).encode()
    if len(wire)>65536:
        raise ValueError("source exceeds original bound")
    return wire,members


def retain(w,group,label,result,gateway):
    save(w,group,label,dict(selected_gateway=gateway,returncode=result.returncode,stdout=result.stdout,stderr=result.stderr))
    if result.returncode or result.stderr or len(result.stdout.encode())>65536:
        raise RuntimeError("remote request incomplete")
    return json.loads(result.stdout)


def install(w):
    if w is eea_mask:
        mask_binding()
    elif w is tamu_remaining:
        require_tamu_remaining()
    elif w is eea_join:
        join_binding()
    elif w in (tamu_order,tamu_positions,tamu_pilot,sim_time,sim_bus):
        require_power_source(w)
    elif w is sim_degree:
        require_simbench_degree()
    elif w is sim_contrast:
        require_simbench_contrast()
    elif w is tamu:
        require_tamu_topology()
    elif w is remaining:
        remaining_binding()
    elif w is m25_gain:
        require_gain_inputs()
    elif w is m25_time:
        require_m25_rows()
    wire,members = package(w)
    save(w,SOURCE,"installation_intent",dict(members=members,scientific_execution=False))
    command = access.transport.python_command(c.protocol.INSTALL,str(w.SNAPSHOT),
              compact([m["name"] for m in members]),str(w.OUTPUT),environment=c.ENV)
    with access.KeyObservationSession(c.protocol.keys()) as session:
        stdin,stdout,stderr = session.hpc.exec_command(command,timeout=45)
        stdin.write(wire)
        stdin.flush()
        stdin.channel.shutdown_write()
        stdin.close()
        reply = access.transport.Result(access.transport.channel_text(stdout.read(65537),"installation output"),
            access.transport.channel_text(stderr.read(65537),"installation stderr"),stdout.channel.recv_exit_status())
        result = retain(w,SOURCE,"installation_result",reply,session.selected_gateway)
    if result!=prior.retained.prepared(members):
        raise RuntimeError("installation unconfirmed")
    save(w,SOURCE,"prepared",result)
    return result



def validation_family(w,group):
    # Covariance solves have distinct orders (56 through 951). Measurements
    # from a small pair must not lower the memory for a different dimension.
    if w is tamu_remaining:
        return VALIDATION_RAM[w]+"/"+group
    return VALIDATION_RAM[w]


def descriptor(w,group,node):
    if node not in w.NODES or group not in GROUPS[w]:
        raise ValueError("unknown group or CPU node")
    output = w.OUTPUT/w.CASE
    args = []
    if w is eea:
        output = output/group
        args = ["--shard",group]
    elif w is tamu_remaining:
        pilot_bytes = require_tamu_remaining()
        output = output/group
        args = ["--shard",group]
    elif w is degree:
        args = ["--case","eea_calibration","--binding",compact(require_pilot(w,group))]
    elif w is remaining:
        output = output/group
        args = ["--shard",group,"--binding",compact(remaining_binding())]
    elif w is eea_join:
        request,parameters=join_binding()
        args = ["--case",w.CASE,"--binding",compact(request)]
    elif w is eea_mask:
        request=mask_binding()
        args = ["--case",w.CASE,"--binding",compact(request)]
    elif w in (tamu_order,tamu_positions,tamu_pilot,sim_time,sim_bus):
        require_power_source(w)
        args = ["--case",w.CASE]
    elif w is sim_degree:
        require_simbench_degree()
        args = ["--case",w.CASE]
    elif w is sim_contrast:
        require_simbench_contrast()
        args = ["--case",w.CASE]
    elif w is tamu:
        require_tamu_topology()
        args = ["--case",w.CASE]
    elif w is m25_gain:
        require_gain_inputs()
        args = ["--case",w.CASE]
    elif w is m25_time:
        require_m25_rows()
        args = ["--case",w.CASE]
    cmd = shlex.join(["timeout","3600s","env",*[k+"="+v for k,v in c.ENV.items()],
                      str(w.PYTHON),"-B",str(w.SNAPSHOT/(w.NAME+".py")),*args,"--write"])
    item=dict(family=w.CASE,group=group,node=node,output=str(output),cmd=cmd,cwd=str(w.ROOT),
                signature="sensing-compressibility/"+w.NAME+"/"+w.CASE+"/"+group,
                cpu_cores=1,ram_mb=4096,allowed_nodes=[node],no_auto_requeue=True)
    if w in VALIDATION_RAM:
        item["ram_resource_family"]=validation_family(w,group)
    if w is tamu_remaining:
        item["pilot_bytes"]=pilot_bytes
    if w is eea_join:
        item.update(control_owners=request["owners"],control_parameters=parameters)
    elif w is eea_mask:
        item["join_binding"]=request
    return item


def dependencies(w,group=None):
    if w is tamu_remaining:
        return w.source_inputs(eea_service,tamu_positions,group)
    if w is tamu_pilot:
        return w.sources.source_inputs(eea_service,tamu_positions)
    if w is eea_mask:
        return w.source_inputs(eea_service)
    if w is sim_time:
        return w.source_inputs(sim_service)
    if w is m25_gain:
        return w.source_inputs(m25.support,m25_raw)
    if w in (remaining,eea_join):
        return w.source_inputs(original_calibration)
    if w is sim_degree:
        return w.degree.source_inputs(sim_service)
    if w is degree:
        return degree.calibration.source_inputs(original_calibration)
    return w.patterns.source_inputs(availability) if w is eea else w.source_inputs()


def node_source(w,group):
    # Substitute the installed modules for the original JSON binding.
    src=c.protocol.NODE
    start=src.index("with (snapshot/members[1]['name'])")
    stop=src.index("import numpy,scipy",start)
    if w is eea:
        if group not in w.GROUPS:
            raise ValueError("unknown EEA mask group")
        binding=f"""adapter=worker.patterns
availability,binder=adapter.modules()
availability.load_modules()
declared=adapter.source_inputs(availability)
target=worker.OUTPUT/case/{group!r}
if {group!r} not in worker.GROUPS:raise RuntimeError('mask group absent')
"""
    elif w is degree:
        binding=f"""adapter=worker.calibration
modules=adapter.load_modules()
declared=adapter.source_inputs(modules.calibration)
target=worker.OUTPUT/case
if worker.SHARD!={group!r}:raise RuntimeError('degree pilot differs')
"""
    elif w is remaining:
        binding=f"""adapter=worker.plan
pilot,modules=worker.load_modules()
declared=worker.source_inputs(modules.calibration)
target=worker.OUTPUT/case/{group!r}
if worker.GROUPS.get({group!r})!={w.GROUPS[group]!r}:raise RuntimeError('EEA control differs')
"""
    elif w is eea_join:
        binding="""adapter=worker.join
declared=worker.source_inputs(worker.load_modules().calibration)
target=worker.OUTPUT/case
"""
    elif w is eea_mask:
        binding="""adapter=worker.panel
declared=worker.source_inputs(worker.load_modules().service)
target=worker.OUTPUT/case
"""
    elif w is tamu_remaining:
        binding=f"""adapter=worker.panel
modules=worker.load_modules()
declared=worker.source_inputs(modules.service,modules.placement,{group!r})
target=worker.OUTPUT/case/{group!r}
parent=next(p for p in pathlib.Path(target).parents if p.exists())
if not parent.is_dir() or not os.access(parent,os.W_OK):
 raise RuntimeError('TAMU pair parent not writable')
fs=os.statvfs(parent)
available_output_bytes=fs.f_bavail*fs.f_frsize
"""
        src=src.replace("capacity_reserved=False)","capacity_reserved=False,available_output_bytes=available_output_bytes)")
    elif w is tamu_pilot:
        binding="""adapter=worker.owners
if pathlib.Path(worker.sources.__file__).resolve()!=snapshot/members[2]['name']:
 raise RuntimeError('wrong TAMU source module')
modules=worker.sources.load_modules()
declared=worker.sources.source_inputs(modules.service,modules.placement)
target=worker.OUTPUT/case
parent=pathlib.Path(worker.OUTPUT).parent
if pathlib.Path(worker.OUTPUT).exists() or not os.access(parent,os.W_OK):
 raise RuntimeError('TAMU comparison output occupied or parent not writable')
fs=os.statvfs(parent)
available_output_bytes=fs.f_bavail*fs.f_frsize
"""
        src=src.replace("capacity_reserved=False)","capacity_reserved=False,available_output_bytes=available_output_bytes)")
    elif w in (tamu_order,tamu_positions):
        binding=("adapter=worker.order\n" if w is tamu_order else "adapter=worker.placement\n")+"""
worker.load_modules()
declared=worker.source_inputs()
target=worker.OUTPUT/case
"""
        if w is tamu_positions:
            binding+="""parent=pathlib.Path(worker.OUTPUT).parent
if pathlib.Path(worker.OUTPUT).exists() or not os.access(parent,os.W_OK):
 raise RuntimeError('TAMU placement output occupied or parent not writable')
fs=os.statvfs(parent)
available_output_bytes=fs.f_bavail*fs.f_frsize
"""
            src=src.replace("capacity_reserved=False)","capacity_reserved=False,available_output_bytes=available_output_bytes)")
    elif w is sim_time:
        binding="""adapter=worker.analysis
declared=worker.source_inputs(worker.load_modules())
target=worker.OUTPUT/case
"""
    elif w is tamu:
        binding="""adapter=worker.paths
pd,nx=worker.load_modules()
declared=worker.source_inputs()
target=worker.OUTPUT/case
parent=pathlib.Path(worker.OUTPUT).parent
if pathlib.Path(worker.OUTPUT).exists() or not os.access(parent,os.W_OK):
 raise RuntimeError('topology output occupied or parent not writable')
fs=os.statvfs(parent)
available_output_bytes=fs.f_bavail*fs.f_frsize
"""
        src=src.replace("capacity_reserved=False)","capacity_reserved=False,available_output_bytes=available_output_bytes,pandas=pd.__version__,networkx=nx.__version__)")
    elif w is sim_contrast:
        binding="""adapter=worker.contrast
worker.load_modules()
declared=worker.source_inputs()
target=worker.OUTPUT/case
"""
    elif w in (m25_time,sim_bus):
        binding="""adapter=worker.analysis
declared=worker.source_inputs()
target=worker.OUTPUT/case
"""
    elif w is m25_gain:
        binding="""adapter=worker.gain
support,raw,core=worker.load_modules()
declared=worker.source_inputs(support,raw)
target=worker.OUTPUT/case
"""
    elif w is sim_degree:
        if group!=w.degree.DEGREE:
            raise ValueError("only the fixed SimBench degree validation curve is eligible")
        binding="""adapter=worker.degree
service,shared=worker.load_modules()
declared=adapter.source_inputs(service)
target=worker.OUTPUT/case
parent=pathlib.Path(worker.OUTPUT).parent
if pathlib.Path(worker.OUTPUT).exists() or not os.access(parent,os.W_OK):
 raise RuntimeError('SimBench validation output occupied or parent not writable')
fs=os.statvfs(parent)
available_output_bytes=fs.f_bavail*fs.f_frsize
numerical_sources={k:str(pathlib.Path(v.__file__).resolve()) for k,v in shared._modules().items()}
"""
        src=src.replace("capacity_reserved=False)","capacity_reserved=False,available_output_bytes=available_output_bytes,numerical_sources=numerical_sources)")
    else:
        binding=("adapter=worker.support\n" if w is m25 else "adapter=worker.sim\n")+"""
worker.load_modules()
declared=worker.source_inputs()
target=worker.OUTPUT/case
"""
    source=src[:start]+binding+"""if (declared!=inputs or worker.CASE!=case or str(target)!=output or str(worker.PYTHON)!=python
 or pathlib.Path(adapter.__file__).resolve()!=snapshot/members[1]['name']):
 raise RuntimeError('installed training modules or input declaration differ')
"""+src[stop:]
    return source.replace("installed training modules","installed validation modules") if w in VALIDATION_RAM else source


def check_admission(item,inputs,facts):
    if ((facts["state"],facts["node"],facts["case"],facts["uid"],facts["gid"])!=
            ("NEW_SUCCESSOR_INPUT_RUNTIME_RESOURCE_ONLY",item["node"],item["family"],1004,1008)
            or facts["runtime"]!=dict(python="3.10.14",numpy="2.1.3",scipy="1.13.1")
            or facts["resource_ready"] is not True
            or any(facts[k] is not False for k in ("arrays_read","scientific_execution","capacity_reserved"))
            or len(facts["inputs"])!=len(inputs)
            or {r["role"]:r["path"] for r in facts["inputs"] if r["ready"] is True} != {k:v["path"] for k,v in inputs.items()}
            or any(inputs[r["role"]].get("existing_observed_size",r["bytes"])!=r["bytes"] for r in facts["inputs"])):
        raise RuntimeError("original files, modules, runtime or resources not ready")
    if item.get("group")==eea_mask.GROUP:
        source,=[r for r in facts["inputs"] if r["role"]=="join"]
        if source["bytes"]!=item["join_binding"]["original_bytes"]:
            raise RuntimeError("accepted EEA join size differs")
    if item.get("group")==eea_join.GROUP:
        sizes={r["role"]:r["bytes"] for r in facts["inputs"]}
        for group,(_,_,n) in item["control_owners"].items():
            role="pilot_complete" if group==degree.SHARD else group
            if sizes[role]!=n:
                raise RuntimeError("accepted EEA calibration size differs: "+group)
    if item.get("group")==sim_degree.degree.DEGREE:
        numerical={k:str(sim_service.NUMERICAL_SNAPSHOT/"scripts/revision"/(name+".py"))
                   for k,name in sim_service.MODULE_NAMES.items()}
        if facts["numerical_sources"]!=numerical or facts["available_output_bytes"]<SIM_OUTPUT_MIN:
            raise RuntimeError("original numerical paths or validation output space insufficient")
    if item.get("group")==tamu.GROUP and (not facts["pandas"] or not facts["networkx"]
            or facts["available_output_bytes"]<8*tamu.N*tamu.N+512+32768):
        raise RuntimeError("TAMU graph imports or distance output space insufficient")
    if item.get("group")==tamu_positions.GROUP and facts["available_output_bytes"]<8*1125*1126+1024**2:
        raise RuntimeError("TAMU placement and eigensystem output space insufficient")
    # Up to three new 2208 x 1125 predictions, daily sums, site scores and ownership.
    if item.get("group")==tamu_pilot.GROUP and facts["available_output_bytes"]<96*1024**2:
        raise RuntimeError("TAMU pilot output space insufficient")
    if item.get("group") in tamu_remaining.GROUPS:
        proof,=[r for r in facts["inputs"] if r["role"]=="pilot_complete"]
        if proof["bytes"]!=item["pilot_bytes"] or facts["available_output_bytes"]<192*1024**2:
            raise RuntimeError("TAMU pilot size or pair output space differs")


def validation_arguments(item):
    args=c.arguments(item)
    args[args.index("--description")+1]={
        eea_mask.GROUP:"EEA 2022 annual availability and daily count checks only, no truth, prediction or loss",
        sim_contrast.GROUP:"SimBench L0 matched placement contrast from accepted summaries only",
        sim_bus.GROUP:"SimBench L0 paired bus contributions from stored validation scores only",
        tamu_pilot.GROUP:"TAMU L0 23-bus matched validation, original primary prediction and three fixed controls",
        **{g:"TAMU L0 paired validation, original primary and three fixed controls "+g for g in tamu_remaining.GROUPS},
        sim_degree.degree.DEGREE:"SimBench L0 physical-degree sample-LMMSE voltage validation scoring, 16 budgets",
        sim_time.GROUP:"SimBench L0 paired time segments from existing validation predictions only"
    }[item["group"]]
    args.remove("--allow-cpu-training")
    i=args.index("--cpu-training-justification")
    del args[i:i+2]
    args.extend(["--ram-resource-family",item["ram_resource_family"]])
    return args


def match(w,row,item,task):
    if w in VALIDATION_RAM and ((item["ram_resource_family"],row.get("ram_resource_family"))!=(validation_family(w,item["group"]),)*2
            or item["ram_mb"]!=4096 or row.get("ram_mb")!=4096):
        label={eea_mask:"EEA",tamu_pilot:"TAMU",tamu_remaining:"TAMU"}.get(w,"SimBench")
        raise RuntimeError(label+" validation requires dedicated resource family and original 4096 MiB")
    change=row.get("last_resource_estimate_update") or {}
    if w is remaining and row.get("ram_mb")!=item["ram_mb"] and change.get("kind")=="ram_learned_prefix_lower":
        # Scheduleurm learns this CPU worker's signature prefix after two samples.
        # Preserve all three quantities: request, queue estimate, historical observation.
        observed=change.get("observed_mb")
        family=str(row.get("ram_resource_family") or row.get("resource_family") or row.get("resource_class") or "").strip()
        if (row.get("node") not in (None,item["node"]) or family
                or row.get("ram_mb_explicit") is not True or change.get("evidence_scope")!="prefix"
                or change.get("sample_count",0)<2 or type(observed) is not int or observed<=0
                or item["ram_mb"]!=4096 or change.get("old_ram_mb")!=item["ram_mb"]
                or change.get("new_ram_mb")!=row["ram_mb"]
                or row["ram_mb"]!=max(512,(observed*6+4)//5) or 100*row["ram_mb"]>85*item["ram_mb"]
                or not row["submitted_at"]<=change["ts"]<=(row.get("started_at") or time.time())):
            raise RuntimeError("unexplained EEA prefix estimate")
        c.original.check_row(row,dict(item,ram_mb=row["ram_mb"]),task)
        return dict(status=row["status"],submitted_ram_mb=item["ram_mb"],queue_ram_mb=row["ram_mb"],
                    estimate_update=change,node=row.get("node"),dispatch_attempt_count=row.get("dispatch_attempt_count"),
                    started_at=row.get("started_at"),finished_at=row.get("finished_at"),exit_code=row.get("exit_code"))
    return c.match(row,item,task)


def require_spatial_129_gap(w,group,node,item):
    if w is not remaining or group!="spatial_coverage_k0129" or node!="node003":
        raise ValueError("only the original EEA 129-site spatial group on node003")
    expected = dict(item,state="CONSUMED_BEFORE_TRAINING_CONTROL_ADMISSION")
    hold = read(path(w,group,"submit.disposition"))
    if (read(path(w,group,"submission_intent"))!=expected
            or (hold["state"],hold["error_type"])!=("HOLD_NO_LATER_REMOTE_OR_CLI_NO_REPLAY","TimeoutError")
            or any(path(w,group,key).exists() for key in ("visibility","fresh_admission","submission_result",
                   "submission_status","receipt","continue_spatial_129_intent","continue_spatial_129.disposition"))):
        raise RuntimeError("spatial continuation not an unattempted pre-admission gap")
    for role in ("main","independent"):
        decision=read(f"logs/stage2_eea_spatial_k0129_gap_{role}_20261213_1449_r1.json")
        if (decision[role],decision["case"],decision["group"],decision["node"],decision["controller"])!=(
                "PASS_PRE_SUBMISSION_GAP_ONLY",w.CASE,group,node,CTRL):
            raise ValueError("both original pre-submission decisions required")
    base="logs/"+Path(CTRL).stem+"_continue_spatial_129"
    review,tests=read(base+"_independent_review.json"),read(base+"_tests.json")
    if (review["independent"]!="PASS" or review["controller"]!=CTRL or tests["controller"]!=CTRL
            or tests["main"]!="PASS" or tests["python_exit"]!=0):
        raise ValueError("reviewed spatial continuation required")


def submit(w,group,node,*,continue_spatial_129=False):
    family=w.CASE
    item, inputs = descriptor(w,group,node), dependencies(w,group)
    if w is eea:
        require_pilot(w,group)
    if continue_spatial_129:
        require_spatial_129_gap(w,group,node,item)
    elif any(path(w,group,k).exists() for k in ("submission_intent","submission_result","receipt")):
        raise RuntimeError("submission consumed; follow original only")
    _,members = package(w)
    if read(path(w,SOURCE,"prepared"))!=prior.retained.prepared(members):
        raise RuntimeError("reviewed installation required")
    if w in VALIDATION_RAM:
        args=validation_arguments(item)
    else:
        args = c.arguments(item)
        args[args.index("--description")+1] = "Training controls "+family+" "+group
        args[args.index("--cpu-training-justification")+1] = "Training masks or physical graph and fixed placements only. No prediction or validation."
    if w is m25:
        args[args.index("--cpu-training-justification")+1] = "M25 original six training weeks only; support counts, no model, validation or future."
    elif w is degree:
        args[args.index("--cpu-training-justification")+1] = "EEA physical degree at 52 sites, seven Tikhonov settings on original training years only."
    elif w is remaining:
        args[args.index("--cpu-training-justification")+1] = "EEA fixed control and budget, seven Tikhonov settings on the four original training years only."
    elif w is eea_join:
        args[args.index("--cpu-training-justification")+1] = "EEA control calibration join on original training axes only. No fitting, validation or future."
    elif w is m25_gain:
        args[args.index("--cpu-training-justification")+1] = "M25 16 original training prefixes, fixed covariance and masks. No refit, validation or future."
    elif w is m25_time:
        args[args.index("--cpu-training-justification")+1] = "M25 original paired training diagnostics only. No fitting, validation or future."
    elif w is tamu:
        args[args.index("--cpu-training-justification")+1] = "TAMU static electrical graph and training IDs only. No time series or model fitting."
    elif w is tamu_order:
        args[args.index("--cpu-training-justification")+1] = "TAMU coverage from stored electrical distances and fixed target IDs. No time series or fitting."
    elif w is tamu_positions:
        args[args.index("--cpu-training-justification")+1] = "TAMU fixed graph degree, physical QR availability and stored coverage. No time series or fitting."
    command = access.transport.python_command(node_source(w,group),node,str(w.SNAPSHOT),item["output"],
              str(w.PYTHON),family,compact(members),compact(inputs),"4096",environment=c.ENV)
    prior.no_existing(item)
    intent="CONSUMED_BEFORE_SIMBENCH_DEGREE_VALIDATION_ADMISSION" if w is sim_degree else "CONSUMED_BEFORE_TRAINING_CONTROL_ADMISSION"
    if w is sim_contrast:
        intent="CONSUMED_BEFORE_SIMBENCH_POINT_CONTRAST_ADMISSION"
    if w is sim_time:
        intent="CONSUMED_BEFORE_SIMBENCH_TIME_STABILITY_ADMISSION"
    if w is sim_bus:
        intent="CONSUMED_BEFORE_SIMBENCH_BUS_CONTRIBUTION_ADMISSION"
    if w is tamu_pilot:
        intent="CONSUMED_BEFORE_TAMU_POSITION_23_ADMISSION"
    if w is tamu_remaining:
        intent="CONSUMED_BEFORE_TAMU_POSITION_PAIR_ADMISSION"
    if w is eea_mask:
        intent="CONSUMED_BEFORE_EEA_ANNUAL_MASK_ADMISSION"
    if continue_spatial_129:
        save(w,group,"continue_spatial_129_intent",dict(item,state="CONSUMED_BEFORE_NEW_SPATIAL_129_ADMISSION"))
    else:
        save(w,group,"submission_intent",dict(item,state=intent))
    start = time.monotonic()
    with access.KeyObservationSession(c.protocol.keys()) as session:
        facts = retain(w,group,"visibility",session.node(node,command,timeout=45),session.selected_gateway)
    check_admission(item,inputs,facts)
    prior.no_existing(item)
    if not 0<=time.monotonic()-start<=120:
        raise RuntimeError("expired admission")
    save(w,group,"fresh_admission",dict(item,captured_epoch=facts["captured_epoch"],capacity_reserved=False,
                                       final_resource_admission="Scheduleurm_live_claim_headroom_node_policy"))
    env = dict(os.environ,SCHEDULEURM_STATE_DIR=str(records.STATE),SCHEDULEURM_NODES_FILE=str(records.STATE/"nodes.json"),
               SCHEDULEURM_RESULT_SYNC_MAX_ATTEMPTS="0")
    for k in access.PASSWORD_ENVIRONMENTS:
        env.pop(k,None)
    try:
        reply = subprocess.run(args,cwd=c.LOCAL,env=env,capture_output=True,text=True,encoding="utf-8",
                               timeout=60,creationflags=subprocess.CREATE_NO_WINDOW if os.name=="nt" else 0)
    except subprocess.TimeoutExpired as exc:
        save(w,group,"submission_result",dict(uncertain=True,stdout=repr(exc.stdout),stderr=repr(exc.stderr)))
        raise RuntimeError("uncertain submission; no replay") from exc
    save(w,group,"submission_result",dict(returncode=reply.returncode,stdout=reply.stdout,stderr=reply.stderr))
    ids = re.findall(r"submitted (t\d+)",reply.stdout,re.I)
    if (reply.returncode or reply.stderr or len(reply.stdout.encode())>65536 or len(ids)!=1
            or ids[0] in ("t30979","t38231","t46049","t30930","t30949","t30954")
            or (w is sim_degree and ids[0]=="t46059")
            or (w in (sim_contrast,sim_time) and ids[0] in ("t46059","t46071"))
            or (w is sim_time and ids[0]=="t46076")
            or (w is sim_bus and ids[0] in ("t46059","t46071","t46076","t46110"))
            or (w in (tamu,tamu_order,tamu_positions) and ids[0] in ("t10578","t11470","t30922","t30932","t30946"))
            or (w in (tamu_order,tamu_positions) and ids[0]=="t46079")
            or (w is tamu_positions and ids[0]=="t46111")
            or (w is tamu_remaining and ids[0]=="t46115")
            or (w in (tamu_pilot,tamu_remaining) and ids[0] in ("t8507","t10578","t11470","t28706","t30922","t30932",
                                             "t30946","t46079","t46111","t46114"))
            or (w is remaining and ids[0] in ("t30981","t46058","t46070"))
            or (w is eea_mask and (ids[0] in ("t30981","t28704",item["join_binding"]["task_id"]) or
                    ids[0] in {v[0] for v in item["join_binding"]["parameters"]}))
            or (w is eea_join and (ids[0] in ("t30981","t46058") or
                    ids[0] in {v[0] for v in item["control_owners"].values()}))
            or (w in (m25_gain,m25_time) and ids[0] in ("t30921","t46062"))
            or (w is m25_time and ids[0] in ("t7278","t11469","t30931","t30932","t46075"))):
        raise RuntimeError("unconfirmed submission; no replay")
    task = ids[0]
    status = match(w,records.exact_queue_records([task])[task],item,task)
    result = dict(item,state=c.original.SUBMITTED,task_id=task,result_sync=False,scientific_acceptance=False)
    save(w,group,"receipt",result)
    save(w,group,"submission_status",status)
    return result


def missing_t46071(w,group,dest):
    """The original intent exists, but neither a Result nor any copy was retained."""
    if w is not sim_degree or group!="physical_degree":
        raise ValueError("only t46071 has this missing receipt")
    gap=read("logs/stage2_simbench_t46071_readback_gap_20261213_1419_r1.json")
    review=read("logs/submit_stage2_training_controls_once_20261213_r1_t46071_independent_review.json")
    cases=read("logs/submit_stage2_training_controls_once_20261213_r1_t46071_tests.json")
    if ((review["controller"],review["independent"],cases["controller"],cases["main"],cases["python_exit"])
            !=(CTRL,"PASS",CTRL,"PASS",0)):
        raise ValueError("reviewed missing-only t46071 collection required")
    old=read(path(w,group,"readback_intent"))
    outcome=read(path(w,group,"collect.disposition"))
    if ((gap["state"],gap["task_id"],gap["node"],gap["local_returncode"])!=
            ("ORIGINAL_COLLECTION_TIMEOUT_NO_RETAINED_EXIT_OR_RESULT","t46071","node005",1)
            or old!=dict(task_id="t46071",node="node005",expected=w.expected("t46071","node005"),observation=gap["observation"])
            or outcome!=dict(state="HOLD_NO_LATER_REMOTE_OR_CLI_NO_REPLAY",error_type="TimeoutError",error="")
            or dest.exists() or any(path(w,group,label).exists() for label in
                ("readback_result","first_copy","missing_t46071_intent","missing_t46071_result","collect_missing_t46071.disposition"))):
        raise RuntimeError("original evidence changed or missing-only request consumed")
    return old


def missing_t46082(w,group,dest):
    """The t46082 gateway connection failed before any exit or summary was obtained."""
    if w is not remaining or group!="physical_only_QR_k0103":
        raise ValueError("only t46082 has this EEA collection gap")
    gap=read("logs/stage2_eea_t46082_readback_gap_20261213_1519_r1.json")
    base="logs/"+Path(CTRL).stem+"_t46082"
    review=read(base+"_independent_review.json")
    cases=read(base+"_tests.json")
    if ((review["controller"],review["independent"],cases["controller"],cases["main"],cases["python_exit"])
            !=(CTRL,"PASS",CTRL,"PASS",0)):
        raise ValueError("reviewed missing-only t46082 collection required")
    old=read(path(w,group,"readback_intent"))
    outcome=read(path(w,group,"collect.disposition"))
    if ((gap["state"],gap["task_id"],gap["node"],gap["group"],gap["local_returncode"])!=
            ("ORIGINAL_COLLECTION_GATEWAY_UNAVAILABLE_NO_RETAINED_EXIT_OR_RESULT","t46082","node003",group,1)
            or old!=dict(task_id="t46082",node="node003",expected=w.expected(group,"t46082","node003"),
                         observation=gap["observation"])
            or outcome["state"]!="HOLD_NO_LATER_REMOTE_OR_CLI_NO_REPLAY" or outcome["error_type"]!="JumpChainUnavailable"
            or dest.exists() or any(path(w,group,label).exists() for label in
                ("readback_result","first_copy","missing_t46082_intent","missing_t46082_result","collect_missing_t46082.disposition"))):
        raise RuntimeError("original evidence changed or missing-only request consumed")
    return old


def collect(w,group,*,missing_only_t46071=False,missing_only_t46082=False,first_t46092=False):
    dest = c.LOCAL/"logs"/(w.NAME+"_originals")/w.CASE/group
    if missing_only_t46071:
        old=missing_t46071(w,group,dest)
    elif missing_only_t46082:
        old=missing_t46082(w,group,dest)
    elif path(w,group,"readback_intent").exists() or dest.exists():
        raise RuntimeError("first collection consumed")
    elif first_t46092:
        if w is not remaining or group!="physical_only_QR_k0052":
            raise ValueError("only t46092 stopped before its first readback")
        gap=read("logs/stage2_eea_t46092_prefix_precollection_20261213_1549_r1.json")
        if (gap["state"]!="LOCAL_PREFIX_ESTIMATE_BEFORE_FIRST_READBACK"
                or gap["first_readback_attempted"] is not False
                or read(path(w,group,"collect.disposition"))!=gap["prior_stop"]
                or any(path(w,group,x).exists() for x in ("readback_result","first_copy","collect_first_t46092.disposition"))):
            raise RuntimeError("changed or consumed t46092 collection")
    elif path(w,group,"collect.disposition").exists():
        raise RuntimeError("original collection disposition exists")
    receipt = read(path(w,group,"receipt"))
    task,node = receipt["task_id"],receipt["node"]
    if (missing_only_t46071 or missing_only_t46082) and (task,node)!=(old["task_id"],old["node"]):
        raise ValueError("original receipt changed")
    item = descriptor(w,group,node)
    if receipt!=dict(item,state=c.original.SUBMITTED,task_id=task,result_sync=False,scientific_acceptance=False):
        raise ValueError("wrong verification receipt")
    row = records.exact_queue_records([task])[task]
    state = match(w,row,item,task)
    if first_t46092:
        saved,=[r for r in gap["queue"] if r["id"]=="t46092"]
        if ((task,node)!=("t46092","node001") or any(row.get(k)!=v for k,v in saved.items() if k!="peak_ram_mb")
                or row.get("launch_fail_count") or row.get("terminal_transition_deferred")
                or row["status"]!="done" or row["exit_code"]!=0):
            raise ValueError("t46092 terminal or estimate changed")
    if not prior.retained.terminal_row(row):
        return dict(state=c.original.NOT_TERMINAL,task_id=task,observation=state)
    if (row["node"]!=node or not row.get("started_at") or type(row.get("exit_code")) is not int
            or not row.get("exit_status_token") or not row["exit_status_path"].startswith("/tmp/scheduleurm_exit_"+task+"_")
            or row.get("log_path")!="/tmp/sched_"+task+".log"):
        raise RuntimeError("verification launch identity incomplete")
    wanted = w.expected(group,task,node) if w in (eea,remaining,tamu_remaining) else w.expected(task,node)
    intent=dict(task_id=task,node=node,expected=wanted,observation=state)
    if (missing_only_t46071 or missing_only_t46082) and (intent!=old or row["status"]!="done" or row["exit_code"]!=0
            or row.get("launch_fail_count")):
        raise ValueError(task+" terminal identity changed")
    stem="missing_"+task if missing_only_t46071 or missing_only_t46082 else "readback"
    save(w,group,stem+"_intent",intent)
    cmd = access.transport.python_command(c.protocol.SMALL_SOURCE,node,task,row["exit_status_path"],row["exit_status_token"],
            row["log_path"],item["output"],str(row["exit_code"]),compact(wanted),environment=c.ENV)
    with access.KeyObservationSession(c.protocol.keys()) as session:
        value = retain(w,group,stem+"_result",session.node(node,cmd,timeout=35),session.selected_gateway)
    if ((value["task_id"],value["node"],value["original_exit_code"],value["original_exit_token_matches"])
            !=(task,node,row["exit_code"],True) or row["exit_code"]):
        raise RuntimeError("failed verification or different original exit")
    if (value["state"]!="NEUTRAL_EXPORT_SMALL_COMPLETE_CAPTURED_ONLY"
            or value["remote_path"]!=item["output"]+"/complete.json"):
        raise RuntimeError("verification file differs")
    body = base64.b64decode(value["data_base64"],validate=True)
    if not 0<len(body)==value["bytes"]<=32768:
        raise RuntimeError("wrong small verification report size")
    report = json.loads(body)
    if (any(type(report[k]) is not type(v) or report[k]!=v for k,v in wanted.items())
            or not 0<report["elapsed_seconds"]<=3600 or not 0<report["peak_rss_kib"]<=4096*1024):
        raise RuntimeError("verification report identity or coverage differs")
    if w is eea_join:
        w.check_counts(report,item["control_owners"])
        if any(r["selected_lambda"]!=item["control_parameters"][g] for g,r in zip(w.KEYS,report["parameters"],strict=True)):
            raise ValueError("joined parameter differs from accepted training selection")
    elif w is eea_mask:
        w.check_counts(report,item["join_binding"])
    elif w in VALIDATION_RAM or w in (tamu_order,tamu_positions):
        w.check_counts(report)
    elif w is tamu:
        admitted=json.loads(read(path(w,group,"visibility"))["stdout"])
        if any(report[k]!=admitted[k] for k in ("pandas","networkx")):
            raise ValueError("topology runtime differs from node admission")
        w.check_counts(report)
    else:
        check_training(w,report)
    dest.mkdir(parents=True,exist_ok=False)
    target = dest/"complete.json"
    with target.open("xb") as out:
        out.write(body)
    if target.read_bytes()!=body:
        raise RuntimeError("verification first copy differs")
    result = dict(state="FIRST_ORIGINAL_SMALL_COPIED_PENDING_ACCEPTANCE",task_id=task,node=node,
                  original=target.relative_to(c.LOCAL).as_posix(),original_bytes=len(body),original_exit_code=0,
                  original_exit_token_matches=True,first_copy_bytes_compared=True,scientific_acceptance=False)
    if w in VALIDATION_RAM:
        result.update(ram_resource_family=row["ram_resource_family"],submitted_ram_mb=item["ram_mb"],queue_ram_mb=row["ram_mb"])
    save(w,group,"first_copy",result)
    return result


def check_training(w,report):
    if w in (eea,m25,degree,remaining,m25_gain,m25_time):
        w.check_counts(report)
        return
    available = report["physical_qr_available"]
    names = ["multilayer_informed_primary","physical_degree"]+(["physical_only_QR"] if available else [])
    if (report["order_names"]!=names or report["order_count"]!=len(names)
            or (not available and report["held"]["physical_only_QR"] not in w.sim.HOLD_QR)
            or (available and "physical_only_QR" in report["held"])):
        raise ValueError("SimBench QR disposition differs")


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase",choices=("install","submit","collect","collect_missing_t46071","collect_missing_t46082",
                                         "collect_first_t46092","continue_spatial_129"))
    parser.add_argument("--case",choices=CASES,required=True)
    parser.add_argument("--group",choices=(*eea.GROUPS,*remaining.GROUPS,"placement","support","training_gain",degree.SHARD,
                                           sim_degree.degree.DEGREE,sim_contrast.GROUP,tamu.GROUP,tamu_order.GROUP,sim_time.GROUP,
                                           m25_time.GROUP,eea_join.GROUP,eea_mask.GROUP,sim_bus.GROUP,tamu_positions.GROUP,
                                           tamu_pilot.GROUP,*tamu_remaining.GROUPS))
    parser.add_argument("--node",choices=eea.NODES)
    args=parser.parse_args()
    w=CASES[args.case]
    group=args.group or SOURCE
    if (Path.cwd().resolve()!=c.LOCAL.resolve() or (args.phase in ("submit","continue_spatial_129"))!=(args.node is not None)
            or (args.phase=="continue_spatial_129" and (w is not remaining or group!="spatial_coverage_k0129" or args.node!="node003"))
            or (args.phase=="collect_missing_t46071" and w is not sim_degree)
            or (args.phase=="collect_missing_t46082" and (w is not remaining or group!="physical_only_QR_k0103"))
            or (args.phase=="collect_first_t46092" and (w is not remaining or group!="physical_only_QR_k0052"))
            or (args.phase=="install")!=(args.group is None)
            or (args.group and args.group not in GROUPS[w])):
        parser.error("canonical cwd; install by case; submit with group/node; collect by case/group")
    try:
        reviewed(w)
        if args.phase=="install":
            result=install(w)
        elif args.phase=="submit":
            result=submit(w,group,args.node)
        elif args.phase=="continue_spatial_129":
            result=submit(w,group,args.node,continue_spatial_129=True)
        elif args.phase=="collect_missing_t46071":
            result=collect(w,group,missing_only_t46071=True)
        elif args.phase=="collect_missing_t46082":
            result=collect(w,group,missing_only_t46082=True)
        elif args.phase=="collect_first_t46092":
            result=collect(w,group,first_t46092=True)
        else:
            result=collect(w,group)
        code=0
    except Exception as exc:
        result=dict(state="HOLD_NO_LATER_REMOTE_OR_CLI_NO_REPLAY",error_type=type(exc).__name__,error=str(exc))
        code=2
    finally:
        for key in access.PASSWORD_ENVIRONMENTS:
            os.environ.pop(key,None)
    if result["state"]!=c.original.NOT_TERMINAL:
        save(w,group,args.phase+".disposition",result)
    print(compact(result))
    return code


if __name__=="__main__":
    raise SystemExit(main())
