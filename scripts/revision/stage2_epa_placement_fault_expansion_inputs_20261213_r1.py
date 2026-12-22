"""JSON-only inputs for one deterministic EPA outage map, not an execution route.

Use the released pilot spec and the existing joint792 accepted-input manifest.
The caller must verify both acceptance decisions before supplying their identity
fields and the two original small reports. The pilot IDs below are submissions,
not evidence of success. Nothing here accepts a pilot or releases a shard.
"""
from pathlib import Path, PurePosixPath
import re
from types import SimpleNamespace


ROOT = PurePosixPath("/home/zhengliang01/scheduleurm_work/sensing-compressibility-stage2-formal-20260912-r2")
DATA = ROOT / "data"
PILOT = "stage2_epa_placement_fault_pilots_20261213_r1"
CHECK = "stage2_epa_placement_fault_check_20261213_r1"
PLACEMENT = "stage2_epa_training_placement_ids_20261114_r1"
NORMAL = "stage2_epa_matched_placement_scoring_20261115_r1"
NORMAL_BASE = "stage2_epa_88101_validation_daily_statistics_20261110_r2/two_cases"
JOIN_INPUTS = "configs/stage2_epa_joint792_inference_20261205_r1.accepted_inputs.json"
SPEC = "configs/" + PILOT + ".reviewed_inputs.json"
CASES = {
    "L1__full_training": dict(plan="stage2_epa_persistent_fault_panel_20261125_r2", priority_plan="t38233",
        join="stage2_epa_l1_fault_join_20261126_r1", joined="t39084", owners=5888,
        placement="t30955", normal_controls="t30957", pilot="t46055", node="node002", budget=23),
    "L2__full_training": dict(plan="stage2_epa_l2_fault_plan_20261126_r1", priority_plan="t39085",
        join="stage2_epa_l2_fault_join_20261205_r1", joined="t44730", owners=7798,
        placement="t30956", normal_controls="t30958", pilot="t46056", node="node005", budget=94),
}


def _require(ok, label):
    if not ok:
        raise ValueError(label)


def source_inputs(case, spec, accepted_inputs):
    """Return 12 bounded server JSON paths without opening data or requiring a pilot decision."""
    c, cfg = CASES[case], spec["cases"][case]
    _require(spec["schema"] == PILOT and spec["data_root"] == str(DATA) and spec["future_read"] is False
             and cfg["budget"] == c["budget"] and spec["normal_primary"] == dict(task="t30919", directory=NORMAL_BASE)
             and accepted_inputs["schema"] == "stage2_epa_joint792_inference_20261205_r1_inputs",
             "wrong pilot or original join manifest")
    for role, folder in (("priority_plan", c["plan"]+"/"+case+"/owner_plan"),
                         ("placement", PLACEMENT+"/"+case),
                         ("normal_controls", NORMAL+"/"+case+"/deterministic")):
        _require(cfg[role] == dict(task=c[role], directory=folder), "wrong original role: " + role)
    roots = {role: DATA/cfg[role]["directory"] for role in ("priority_plan","placement","normal_controls")}
    roots.update(joined=DATA/c["join"]/case, pilot=DATA/PILOT/case)
    for key, task, path in (("normal","t30919",DATA/NORMAL_BASE),
                            (case[:2].lower()+"_fault",c["joined"],roots["joined"])):
        row = accepted_inputs["inputs"][key]
        _require((row["task_id"], row["source_directory"]) == (task,str(path)), "wrong accepted source: " + key)
    files = {}
    def add(role, name, limit):
        files[role+"."+name] = dict(task_id=c[role], path=str(roots[role]/(name+".json")), max_bytes=limit)
    for role in roots:
        add(role,"complete",32768)
    add("priority_plan","owner_plan",16777216)
    add("joined","nominal_owner_join",16777216)
    add("placement","placement_orders",524288)
    for name in ("ledger","columns"):
        add("normal_controls",name,1048576)
    for name in ("owner_records","pairs"):
        add("pilot",name,262144)
    return files


def _decisions(case, main, independent, original, checked):
    """Check lineage, not decision vocabulary: the submitted ID alone is insufficient."""
    c = CASES[case]
    task = checked["scheduler_task_id"]
    _require(re.fullmatch(r"t\d+",task) and task != c["pilot"] and all(
        (d["case"],d["pilot_task_id"],d["verification_task_id"]) == (case,c["pilot"],task)
        for d in (main,independent)), "case-specific pilot and verification identities required")
    _require((original["schema"],original["case"],original["scheduler_task_id"],original["node"],
              original["original_budget"],original["state"]) == (PILOT,case,c["pilot"],c["node"],c["budget"],
              "PLACEMENT_FAULT_PILOT_DAILY_PUBLISHED_PENDING_STORED_ACCEPTANCE")
             and (checked["schema"],checked["case"],checked["task_id"],checked["node"],checked["budget"],
                  checked["state"]) == (CHECK,case,c["pilot"],c["node"],c["budget"],
                  "PLACEMENT_FAULT_PILOT_STORED_VERIFIED_PENDING_ACCEPTANCE")
             and checked["prediction_recomputed"] is False
             and all(d["future_read"] is False and d["inference_or_selection"] is False for d in (original,checked))
             and all(original[k] == checked[k] for k in ("computed_owner_coordinates","nominal_conditions",
                     "aliases","paired_columns","calendar_days","valid_counts")), "original pilot and check differ")


def _join(case, plan, joined):
    """L2 publishes by direct batch owner, not in the planning ledger's row order."""
    c = CASES[case]
    _require((plan["schema"],plan["case"],len(plan["owners"]),plan["all_random_replicates_retained"]) ==
             (c["plan"],case,c["owners"],99) and plan["future_read"] is False and joined["future_read"] is False
             and len(joined["normal_references"])==44, "original plan or normal references differ")
    rows = {r["coordinate_key"]:r for r in plan["ledger"]}
    _require(len(rows)==len(plan["ledger"])==len(joined["nominal_coordinates"])==8800,
             "primary plan coverage differs")
    for r in joined["nominal_coordinates"]:
        base = rows.pop(r["coordinate_key"],None)
        _require(base and all(r[k]==v for k,v in base.items())
                 and r["source_directory"]==plan["owners"][base["owner_key"]]["source_directory"],
                 "original nominal coordinate differs")


def assemble(case, spec, accepted_inputs, *, main, independent, original, checked, pilot, expansion):
    """Future compute-node caller supplies the installed pilot and reviewed map modules."""
    _decisions(case,main,independent,original,checked)
    c = CASES[case]
    files = source_inputs(case,spec,accepted_inputs)
    _require(Path(pilot.__file__).resolve().as_posix()==str(ROOT/"code_snapshots"/PILOT/(PILOT+".py")),
             "original placement pilot module required")
    pilot.validate_spec(spec)
    placement = pilot._module(pilot.source_modules()["placement"])
    def read(key):
        f = files[key]
        return placement.read_json(f["path"],f["max_bytes"])
    reports = {}
    for role in ("priority_plan","joined","placement","normal_controls","pilot"):
        r = reports[role] = read(role+".complete")
        _require((r["case"],r["scheduler_task_id"],r["uid"],r["gid"])==(case,c[role],1004,1008)
                 and r["validation_or_future_read" if role=="placement" else "future_read"] is False,
                 "wrong original publication: "+role)
    _require(reports["pilot"]==original, "pilot differs from its accepted small report")
    p, j, n = (reports[k] for k in ("priority_plan","joined","normal_controls"))
    _require(p["schema"]==c["plan"] and p["training_assets_only"] is True
             and p["owner_plan_bytes"]==Path(files["priority_plan.owner_plan"]["path"]).stat().st_size
             and (j["schema"],j["state"],j["owner_plan_task"],j["random_replicates"],j["unique_owner_coordinates"])
             == (c["join"],case[:2]+"_NOMINAL_FAULT_PANEL_DESCRIPTIVE_JOIN_PUBLISHED_NOT_INFERRED",
                 c["priority_plan"],99,c["owners"])
             and j["stored_daily_counts_exact"] is True and j["original_random_weights_preserved"] is True,
             "training plan or accepted join differs")
    _require((n["schema"],n["state"],n["shard"],n["placement_task"],n["primary_daily_task"]) ==
             (NORMAL,"MATCHED_PLACEMENT_DAILY_LOSSES_PUBLISHED_NOT_INFERENCE","deterministic",c["placement"],
              "t30919"), "normal placement publication differs")
    plan, joined = read("priority_plan.owner_plan"), read("joined.nominal_owner_join")
    _join(case,plan,joined)
    # As in verify_stored, only the three JSON station axes are adapted to bind_orders.
    # No training matrix, validation payload, prediction or saved daily array is loaded.
    axis = SimpleNamespace(physical_ids=pilot.np.asarray(plan["physical_ids"]),
                           complete_ranking=pilot.np.asarray(plan["complete_training_ranking"]),
                           sentinel_rows=pilot.np.asarray(plan["fixed_sentinel_rows"]))
    orders = placement.bind_orders(case,reports["placement"],read("placement.placement_orders"),axis)
    return expansion.build_expansion(case,spec,orders,plan,joined,read("normal_controls.ledger"),
        read("normal_controls.columns"),original,read("pilot.owner_records"),read("pilot.pairs"))
