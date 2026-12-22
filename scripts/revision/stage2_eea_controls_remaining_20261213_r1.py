"""EEA deterministic training calibration after t46070. No data reads here."""
from pathlib import PurePosixPath

PILOT = "stage2_eea_controls_calibration_worker_20261213_r1"
ADAPTER = "stage2_eea_controls_calibration_20261213_r1"
ROOT = PurePosixPath("/home/zhengliang01/scheduleurm_work/sensing-compressibility-stage2-formal-20260912-r2")
PREVIOUS = ROOT/"code_snapshots"/PILOT
CASE = "eea_l0"
ORIGINAL = f"logs/{PILOT}_originals/{CASE}/physical_degree_k0052/complete.json"
PROFILE = dict(order_name="physical_degree",budget=52,annual_counts=[791088,802219,817493,814571],
               maximum_year_patterns=758,seven_lambda_factorization_coordinates=16163)
REMAINING_COST = 796271


def groups(cal):
    targets = {f"{arm}_k{k:04d}":(arm,k) for arm in cal.CONTROL for k in cal.GRID
               if (arm,k)!=("physical_degree",52)}
    if (len(targets)!=35 or cal.FIRST!=("physical_degree",52)
            or cal.CONTROL!=("physical_degree","spatial_coverage","physical_only_QR")):
        raise ValueError("wrong deterministic calibration coordinates")
    return targets


def binding(main,independent,placement,profile):
    # Return only the fields needed to carry both decisions and the no-alias finding.
    decisions = {}
    for role,record in (("main",main),("independent",independent)):
        keys = (role,"task_id","node","group","original","original_exit_code","selected_lambda")
        if tuple(record[k] for k in keys)!=("PASS_TRAINING_CALIBRATION_ONLY","t46070","node005",
                "physical_degree_k0052",ORIGINAL,0,1e-4):
            raise ValueError("t46070 training acceptance required")
        decisions[role] = {k:record[k] for k in keys}
    if (main["training_profile"]!=PROFILE or main["pooled_unretained_count_per_parameter"]!=3225371
            or independent["annual_unretained_targets"]!=PROFILE["annual_counts"]
            or independent["pooled_unretained_count_per_lambda"]!=3225371
            or independent["seven_lambda_factorization_coordinates"]!=16163):
        raise ValueError("pilot annual denominators or cost differ")
    for role,keys in (("main",("training_profile","pooled_unretained_count_per_parameter")),
                      ("independent",("annual_unretained_targets","pooled_unretained_count_per_lambda",
                                      "seven_lambda_factorization_coordinates"))):
        record = main if role=="main" else independent
        decisions[role].update({k:record[k] for k in keys})
    fields = ("case","task_id","node","original_exit_code","ledger_rows","newly_scored",
              "original_primary_prediction_reused","direct_aliases")
    if tuple(placement[k] for k in fields)!=(CASE,"t30981","node003",0,48,36,12,0):
        raise ValueError("t30981 disjoint placement ownership required")
    if (profile["scheduler_task_id"]!="t46058" or profile["shard"]!="deterministic"
            or profile["node"]!="node003" or profile["case"]!=CASE or profile["placement_task"]!="t30979"
            or profile["within_mask_limits"]!=36 or profile["blocked"]!=0
            or profile["eligible_seven_lambda_factorizations"]!=812434 or profile["validation_or_future_read"]):
        raise ValueError("original training mask profile required")
    return dict(**decisions,placement={k:placement[k] for k in fields},profile=profile)


def residual_plan(cal,costs,pilot):
    if ((pilot["schema"],pilot["scheduler_task_id"],pilot["node"],pilot["shard"])!=
            (PILOT,"t46070","node005","physical_degree_k0052")
            or pilot["training_profile"]!=PROFILE or pilot["selected_lambda"]!=1e-4
            or costs[cal.FIRST]!=PROFILE):
        raise ValueError("published pilot and original profile differ")
    remaining = {group:costs[pair] for group,pair in groups(cal).items()}
    if (len(costs)!=36 or any((p["order_name"],p["budget"])!=pair
            for pair,p in costs.items()) or sum(p["seven_lambda_factorization_coordinates"]
            for p in remaining.values())!=REMAINING_COST):
        raise ValueError("residual coordinates or cost differ")
    return remaining
