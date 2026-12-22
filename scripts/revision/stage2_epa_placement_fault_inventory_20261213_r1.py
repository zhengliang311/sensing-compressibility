"""Case-specific EPA location/outage dependencies, before installation or node admission.

Only the local plan, source map and original code-installation receipts are used.
The worker remains responsible for binding the actual station axes, daily files
and direct owner columns on the node. No validation outcomes enter this step.
"""
import json
from pathlib import Path, PurePosixPath

from scripts.revision import stage2_epa_88101_service_file_binding_20261109_r1 as files
from scripts.revision import stage2_epa_placement_fault_pilots_20261213_r1 as pilot


LOCAL = Path(__file__).resolve().parents[2]
PLAN = "configs/" + pilot.NAME + ".json"
MAP = "configs/stage2_epa_placement_fault_pilot_sources_20261213_r1.json"


def read_metadata():
    def read(path):
        return json.loads((LOCAL / path).read_text(encoding="utf-8"))

    mapping = read(MAP)
    receipts = {role: read(item["record"]) for role, item in mapping["installed_modules"].items()}
    return read(PLAN), mapping, receipts


def _installed(mapping, receipts):
    root = PurePosixPath(mapping["snapshot_root"])
    if root != pilot.ROOT / "code_snapshots":
        raise ValueError("snapshot root differs")
    modules, dependencies = mapping["installed_modules"], {}
    for role in ("placement", "fault"):
        path = root / modules[role]["path"]
        receipt = receipts[role]
        sizes = {m["name"]: m["bytes"] for m in receipt["members"]}
        if (path.as_posix() != pilot.source_modules()[role]
                or receipt["state"] != "NEW_MIDPOINT_WORKER_CONFIG_INSTALLED_ONLY"
                or receipt["first_copy_bytes_compared"] is not True or sizes.get(path.name, 0) <= 0):
            raise ValueError("unmatched installed helper: " + role)
        dependencies[path.as_posix()] = sizes[path.name]
    service = modules["service"]
    receipt = receipts["service"]
    snapshot = root / service["directory"]
    sizes = {m["name"]: m["bytes"] for m in receipt["members"] if m["name"].startswith("scripts/")}
    if (receipt["state"] != "NEW_EPA_VALIDATION_SOURCE_CLOSURE_INSTALLED_ONLY"
            or receipt["snapshot"] != snapshot.as_posix()
            or snapshot.name != "stage2_epa_88101_validation_service_20261109_r1"
            or len(sizes) != 13 or not set(service["direct_imports"]).issubset(sizes)):
        raise ValueError("original installed service package differs")
    # The two package initializers are real, zero-byte members of this installation.
    dependencies.update({(snapshot / name).as_posix(): size for name, size in sizes.items()})
    return dependencies


def inventory(case, spec, mapping, receipts):
    """Resolve one case only. The returned paths are not evidence of current visibility."""
    if (case not in pilot.CASES or mapping["planning_record"] != PLAN
            or spec["schema"] != pilot.NAME or spec["future_read"] is not False
            or mapping["data_root"] != spec["data_root"]
            or spec["data_root"] != (pilot.ROOT / "data").as_posix()):
        raise ValueError("pilot identity or validation scope differs")
    cfg = spec["cases"][case]
    fit = files.training.CASES[case]
    training = {key: fit[key + "_task"] for key in ("boundary", "graph", "guidance", "fit")}
    if (cfg["training"] != training or spec["partition_task"] != "t30664"
            or (cfg["N"], cfg["K"], cfg["sentinels"]) != (fit["N"], fit["K"], fit["sentinel_count"])):
        raise ValueError("accepted training or partition identity differs")
    tasks = dict(training, partition=spec["partition_task"],
                 fixed_validation=files.transfer.specification(case)["input_task"])
    refs = pilot._references(case, spec)
    tasks.update({key: item["task"] for key, item in refs.items()})
    sources = pilot.source_inputs(case, spec, files)
    groups = mapping["training_and_validation"] | mapping["pairing_sources"]
    paths, evidence = {}, {}
    for role, expected in tasks.items():
        group = groups[role]
        entry = group["cases"][case] if "cases" in group else group
        task = entry["tasks"][case] if "tasks" in entry else entry["task"]
        folder = entry.get("directory", group.get("directory")).format(case=case)
        if task != expected or (role in refs and folder != refs[role]["directory"]):
            raise ValueError("case-specific source differs: " + role)
        evidence[role] = entry["acceptance"]
        items = group["files"]
        if role in refs:
            items = {role + "." + PurePosixPath(name).stem: name for name in items}
        for key, filename in items.items():
            path = pilot.ROOT / "data" / folder / filename.format(case=case)
            paths[key] = path.as_posix()
    if paths != {key: entry["path"] for key, entry in sources.items()}:
        raise ValueError("case map and worker input paths differ")
    return dict(case=case, budget=cfg["budget"], source_tasks=tasks, acceptance_records=evidence,
                data=sources, installed_code_bytes=_installed(mapping, receipts),
                output=(pilot.OUTPUT / case).as_posix(), state="LOCAL_INVENTORY_ONLY_NOT_ADMITTED")
