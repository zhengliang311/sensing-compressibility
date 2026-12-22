"""One EPA deterministic placement/outage ownership map; no scoring or release.

The caller must first check the case's real main and independent decisions and
bind their identities plus the original pilot/check reports. The input adapter
checks lineage only. Mixed metadata JSONs are parsed but losses are not used.
"""
import argparse
import base64
from collections import Counter, defaultdict
import importlib.util
import json
import os
from pathlib import Path
import re
import socket
import sys
import time
import zlib

sys.path.insert(0, str(Path(__file__).resolve().parent))
import stage2_epa_placement_fault_expansion_inputs_20261213_r1 as inputs
import stage2_epa_placement_fault_expansion_20261213_r1 as expansion


NAME = "stage2_epa_placement_fault_map_worker_20261213_r1"
STATE = "EPA_DETERMINISTIC_OUTAGE_MAP_ONLY_PENDING_REVIEW"
ROOT, CASES = inputs.ROOT, inputs.CASES
PYTHON = ROOT.parent / "conda_envs/scomp-py310/bin/python"
SNAPSHOT, OUTPUT = ROOT / "code_snapshots" / NAME, ROOT / "data" / NAME
NODES = tuple(f"node{i:03d}" for i in range(1, 7))
RUNTIME = dict(python="3.10.14", numpy="2.1.3", scipy="1.13.1")
MAP_LIMIT = 32 * 1024**2
PILOT = ROOT / "code_snapshots" / inputs.PILOT / (inputs.PILOT + ".py")
PLACEMENT = ROOT / "code_snapshots" / inputs.NORMAL / (inputs.NORMAL + ".py")
OLD_CODE = {"pilot_source": (PILOT, 19451), "placement_source": (PLACEMENT, 19645)}


def source_inputs(case, request):
    """The adapter's twelve JSONs and the two previously installed source modules."""
    files = inputs.source_inputs(case, request["spec"], request["accepted_inputs"])
    for role, (path, size) in OLD_CODE.items():
        files[role] = dict(path=str(path), bytes=size, max_bytes=size)
    return files


def load_pilot():
    if any(Path(path).stat().st_size != size for path, size in OLD_CODE.values()):
        raise ValueError("installed EPA pilot or placement source length differs")
    loader = importlib.util.spec_from_file_location(inputs.PILOT, str(PILOT))
    pilot = importlib.util.module_from_spec(loader)
    loader.loader.exec_module(pilot)
    if pilot.source_modules()["placement"] != str(PLACEMENT):
        raise ValueError("original placement binder differs")
    return pilot


def expected(case, request, task, node):
    inputs._decisions(case, request["main"], request["independent"], request["original"], request["checked"])
    check = request["checked"]["scheduler_task_id"]
    cfg = CASES[case]
    if node not in NODES or not re.fullmatch(r"t\d+", task) or task in (cfg["pilot"], check):
        raise ValueError("new map task on a compute node required")
    return dict(schema=NAME, state=STATE, case=case, scheduler_task_id=task, node=node,
                uid=1004, gid=1008, runtime=RUNTIME, output=str(OUTPUT/case), map_file="map.json",
                pilot_task_id=cfg["pilot"], verification_task_id=check,
                priority_plan_task=cfg["priority_plan"], nominal_join_task=cfg["joined"],
                method=expansion.METHOD, views=list(expansion.VIEWS), budgets=list(expansion.GRID[case]),
                prediction_recomputed=False, daily_arrays_read=False, future_read=False,
                inference_or_selection=False, scientific_acceptance=False)


def summarize(mapping, original):
    """Close nominal weights before counting direct owners. Full-set rows reuse the primary."""
    case, owners = mapping["case"], mapping["owners"]
    grid = expansion.GRID[case]
    arms = ["physical_degree", "spatial_coverage"] + ([expansion.QR] if case == "L1__full_training" else [])
    if (original["case"] != case or original["controls"] != arms or mapping["pilot_task"] != original["scheduler_task_id"]
            or set(mapping["new_by_budget"]) != {str(k) for k in grid}):
        raise ValueError("pilot, controls or worklist budgets differ")
    by_budget = defaultdict(list)
    for row in mapping["ledger"]:
        by_budget[row["original_budget"]].append(row)
    if set(by_budget) != set(grid) or len(mapping["ledger"]) != mapping["nominal_conditions"]:
        raise ValueError("nominal coverage differs")
    expected = {(arm, p, r) for arm in arms for p in expansion.PRIORITIES for r in expansion.RATES}
    referenced, direct, counts = set(), set(), []
    for k in grid:
        rows = by_budget[k]
        if len(rows) != len(expected) or {(r["arm"], r["priority"], r["nominal_percent"]) for r in rows} != expected:
            raise ValueError("missing or duplicate nominal condition")
        primary, pilot, new = set(), set(), set()
        hits = Counter()
        for row in rows:
            denominator = 1 if row["priority"] == "leverage" else 99
            if (row["weight_numerator"], row["weight_denominator"]) != (1, denominator):
                raise ValueError("nominal random or directed weight differs")
            main, key = row["primary_fault_owner"], row["control_fault_owner"]
            owner = owners[key]
            source = owner["source"]
            if (owners[main]["source"] != "primary" or row["full_set_alias"] != (k == grid[-1])
                    or (k == grid[-1]) != (main == key)
                    or (k != grid[-1] and (source not in ("new", "placement_pilot")
                                           or owner["original_budget"] != k))):
                raise ValueError("control owner or full-set reference differs")
            primary.add(main)
            hits[source] += 1
            if source == "placement_pilot":
                pilot.add(key)
            elif source == "new":
                new.add(key)
        work = mapping["new_by_budget"][str(k)]
        if (set(work) != new or len(work) != len(new) or direct.intersection(new)
                or len(pilot) != (original["computed_owner_coordinates"] if k == original["original_budget"] else 0)):
            raise ValueError("duplicate, omitted or already computed owner")
        direct.update(new)
        referenced.update(primary | pilot | new)
        counts.append(dict(budget=k, nominal_controls=len(rows), new_owners=len(new),
            new_alias_rows=hits["new"]-len(new), pilot_owners_reused=len(pilot),
            pilot_reference_rows=hits["placement_pilot"], full_set_reference_rows=hits["primary"],
            primary_owners_reused=len(primary)))
    if referenced != set(owners) or Counter(o["source"] for o in owners.values()) != mapping["owner_counts"]:
        raise ValueError("unreferenced or miscounted source")
    return dict(by_budget=counts, owner_counts=mapping["owner_counts"], controls=arms,
                unavailable=mapping["unavailable"], nominal_conditions=len(mapping["ledger"]),
                groups_per_priority_family=len(grid)*len(arms)*len(expansion.RATES),
                random_draws_per_group=99, directed_draws_per_group=1, nominal_weights_exact=True,
                new_owners=len(direct), control_rows_reusing_work=len(mapping["ledger"])-len(direct),
                equal_survivor_groups_not_redirected=len(mapping["same_survivors_only_not_reused"]))


def encode(value, bound):
    data = (json.dumps(value, separators=(",", ":"), allow_nan=False)+"\n").encode()
    if len(data) > bound:
        raise ValueError("map or small report too large")
    return data


def publish(directory, body, report):
    """Only the bounded complete report is intended for small collection."""
    summary = encode(dict(report, map_bytes=len(body)), 32768)
    directory.mkdir(parents=True, exist_ok=False)
    with (directory/"map.json").open("xb") as stream:
        stream.write(body)
    with (directory/"complete.json").open("xb") as stream:
        stream.write(summary)
    return len(summary)


def decode_request(argument):
    """One compact argument keeps both pilot decisions and original reports intact."""
    return json.loads(zlib.decompress(base64.b64decode(argument, validate=True)))


def main():
    import resource
    import scipy
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--case", choices=CASES, required=True)
    parser.add_argument("--request", type=decode_request, required=True)
    parser.add_argument("--write", action="store_true", required=True)
    args = parser.parse_args()
    case, request = args.case, args.request
    task = os.environ.get("SCHEDULEURM_TASK_ID", "")
    report = expected(case, request, task, socket.gethostname().split(".", 1)[0])
    directory = Path(report["output"])
    if (not os.environ.get("SCHEDULEURM_LAUNCH_TOKEN") or (os.getuid(), os.getgid()) != (1004, 1008)
            or Path.cwd().resolve() != Path(ROOT) or Path(sys.executable).resolve() != Path(PYTHON).resolve()
            or Path(__file__).resolve() != Path(SNAPSHOT/(NAME+".py"))
            or any(Path(m.__file__).resolve() != Path(SNAPSHOT/(m.__name__+".py")) for m in (inputs, expansion))
            or any(os.getenv(k) != "1" for k in ("OMP_NUM_THREADS","OPENBLAS_NUM_THREADS","MKL_NUM_THREADS"))
            or directory.exists()):
        raise RuntimeError("wrong map execution context or occupied output")
    started = time.monotonic()
    resource.setrlimit(resource.RLIMIT_AS, (4*1024**3,)*2)
    pilot = load_pilot()
    if dict(python=sys.version.split()[0], numpy=pilot.np.__version__, scipy=scipy.__version__) != RUNTIME:
        raise RuntimeError("map runtime differs")
    mapping = inputs.assemble(case, pilot=pilot, expansion=expansion, **request)
    report.update(summarize(mapping, request["original"]))
    body = encode(mapping, MAP_LIMIT)
    report.update(elapsed_seconds=time.monotonic()-started,
                  peak_rss_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)
    size = publish(directory, body, report)
    print(json.dumps(dict(case=case, task_id=task, state=STATE, complete_bytes=size)))


if __name__ == "__main__":
    main()
