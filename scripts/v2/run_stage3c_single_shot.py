"""Verify Stage 3B artifacts and retain write-once Stage 3C release receipts."""

import argparse
from contextlib import contextmanager
from datetime import datetime, timezone
from hashlib import sha256
from importlib.metadata import version
import json
import os
from pathlib import Path
import platform
import re
import socket
import subprocess
import sys
from tempfile import TemporaryDirectory
from time import perf_counter

ROOT = Path(__file__).resolve().parents[2]
if __name__ == "__main__":
    sys.dont_write_bytecode = True
    sys.path.insert(0, str(ROOT))

from sensingcompress.v2 import receipts
from sensingcompress.v2.scaling_protocol import canonical_sha256


EXPECTED_ROSTER_SHA256 = "78f8e59c23dd970507498ccfeb88735b8bf5c34f54dfbc7fb99c47fc4f4ad705"
EXPECTED_EXPORT_SHA256 = "cf7c82fcd703d2664ce62af5bf2318ece57eb0555369076babd8cef414fe11cd"
EXPECTED_PRIMARY_FREEZE_SHA256 = "80baa1883bcc53d81dc74f16ae1e1805aca3477667595f9db97d2fb1da6aecde"
EXPECTED_RETRO_FREEZE_SHA256 = "82955a211274c9f91edd2c55171c0c39bc2a136d5006d2e5f4604870b1a434bc"
EXPECTED_ALLOWLIST_SHA256 = "3929cf38045b16c4fdabbf1be9f5a23e64128145fbc212a0c9ddbd2f8c3e323a"
PRIMARY_5_PANELS = ("eea_europe_L2", "simbench_L2", "tamu_voltage_N10000",
                    "usgs_conus_L2_q", "webtris_all_active_L2")
RETROSPECTIVE_EPA_PANELS = ("epa_us_L2",)
SUITES = {"primary_5l2": (PRIMARY_5_PANELS, EXPECTED_PRIMARY_FREEZE_SHA256),
          "retrospective_epa_l2": (RETROSPECTIVE_EPA_PANELS, EXPECTED_RETRO_FREEZE_SHA256)}
ANCHORS = ("pems_d4_fwy101_L0", "epa_ca_L0", "feederbw_4ch_p_mean", "lamah_ce_L0_q_aspub")
THREAD_VARS = ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS",
               "NUMEXPR_NUM_THREADS", "VECLIB_MAXIMUM_THREADS")
SPLIT_FILES = ("train.npz", "meta.npz", "val.npz")
_blind_depth = None


def forbid_val_open(event, args):
    if _blind_depth and event == "open" and not isinstance(args[0], int):
        if os.path.basename(os.fsdecode(args[0])).casefold() == "val.npz":
            raise AssertionError(f"Forbidden val.npz access: {args[0]}")


@contextmanager
def no_validation_reads():
    # Hooks are permanent. Install once and allow later, separate D4 verification.
    global _blind_depth
    if _blind_depth is None:
        sys.addaudithook(forbid_val_open)
        _blind_depth = 0
    _blind_depth += 1
    try:
        yield
    finally:
        _blind_depth -= 1


def write_once(path, data):
    """Publish original runner bytes or a JSON receipt without replacing an existing file."""
    if not isinstance(data, bytes):
        data = (json.dumps(data, indent=2, allow_nan=False) + "\n").encode("utf-8")
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o644)
    with os.fdopen(fd, "wb") as stream:
        stream.write(data)


def _must_be_new(path):
    if path.exists():
        raise FileExistsError(str(path))


def _blind_object(obj):
    if obj.get("val_files_opened", 0) != 0:
        raise ValueError("Expected val_files_opened == 0")
    return obj


def _check_digest(obj, key):
    if canonical_sha256({k: v for k, v in obj.items() if k != key}) != obj.get(key):
        raise ValueError(f"{key} mismatch")


def read_pinned_json(path, key, expected):
    obj = json.loads(Path(path).read_bytes(), object_hook=_blind_object)
    if obj.get(key) != expected:
        raise ValueError(f"{key} differs from external commitment")
    _check_digest(obj, key)
    if key == "freeze_sha256":
        for part in obj.get("slices", []):
            _check_digest(part, key)
    return obj


def _verify_ledger(args):
    root = args.remote_root
    files = {}
    for line in args.ledger_txt.read_text(encoding="utf-8").splitlines():
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        digest, name = line.split(maxsplit=1)
        path = Path(name.strip())
        if path.is_absolute() or ".." in path.parts or path in files:
            raise ValueError(f"Invalid or duplicate ledger path: {name}")
        files[path] = digest
    roster = Path("stage3b_roster_and_crosswalk.json")
    export = Path("stage3b_l2_descriptors.json")
    primary = Path("frozen/stage3b_frozen_l2_predictions.json")
    retro = Path("frozen/stage3b_frozen_retrospective_predictions.json")
    allow = Path("frozen/stage3c_dev_allowlist.json")
    if len(files) != 8 or not {roster, export, primary, retro, allow} <= files.keys():
        raise ValueError("Expected 8 distinct Stage 3B files including all pinned artifacts")
    for path, digest in files.items():
        actual = receipts.digest(root / path)
        if path == allow and actual != args.expected_allowlist_sha256:
            raise ValueError("Independent allowlist SHA-256 mismatch")
        if actual != digest:
            raise ValueError(f"Ledger SHA-256 mismatch for {path}")
    read_pinned_json(root / roster, "roster_sha256", args.expected_roster_sha256)
    read_pinned_json(root / export, "export_sha256", args.expected_export_sha256)
    verified = 0
    for path, expected in ((primary, args.expected_primary_freeze_sha256),
                           (retro, args.expected_retro_freeze_sha256)):
        count = len(read_pinned_json(root / path, "freeze_sha256", expected)["slices"])
        if count != 12:
            raise ValueError(f"Expected 12 frozen slices in {path}")
        verified += count
    return dict(files_verified=len(files), slices_verified=verified, val_files_opened=0,
                roster_sha256=args.expected_roster_sha256, export_sha256=args.expected_export_sha256,
                primary_freeze_sha256=args.expected_primary_freeze_sha256,
                retro_freeze_sha256=args.expected_retro_freeze_sha256,
                allowlist_sha256=args.expected_allowlist_sha256)


def _utc():
    return datetime.now(timezone.utc).isoformat()


def _commit():
    synced = ROOT / ".synced_commit_sha"
    if synced.is_file() and (commit := synced.read_text().strip()):
        return commit
    return subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()


def _panels(csv):
    panels = [s.strip() for s in csv.split(",")]
    if not all(panels) or len(set(panels)) != len(panels):
        raise ValueError("Expected distinct nonempty panel IDs")
    return panels


def _init_release(args):
    default_panels, freeze = SUITES[args.suite]
    panels = args.panels or default_panels
    excluded = RETROSPECTIVE_EPA_PANELS if args.suite == "primary_5l2" else PRIMARY_5_PANELS
    if not set(panels).isdisjoint(excluded):
        raise ValueError("Primary and retrospective EPA panels require separate releases")
    lock = dict(release_id=args.release_id, suite=args.suite, expected_panels=sorted(panels),
                expected_roster_sha256=args.expected_roster_sha256,
                expected_freeze_sha256=args.expected_freeze_sha256 or freeze,
                expected_allowlist_sha256=args.expected_allowlist_sha256,
                code_commit=args.code_commit or _commit(), threads=args.threads,
                python_version=platform.python_version(), numpy_version=version("numpy"),
                scipy_version=version("scipy"), threadpoolctl_version=version("threadpoolctl"),
                hostname=socket.gethostname(), initialized_at_utc=_utc(), status="initialized")
    write_once(args.release_dir / "release_lock.json", lock)
    return lock


def _release(folder):
    lock = receipts.load(folder / "release_lock.json")
    _must_be_new(folder / "release_completed.json")
    return lock


def _identity(lock):
    return dict(release_id=lock["release_id"], suite=lock["suite"],
                freeze_sha256=lock["expected_freeze_sha256"],
                roster_sha256=lock["expected_roster_sha256"],
                allowlist_sha256=lock["expected_allowlist_sha256"])


def _verify_inputs(args, lock, panels):
    allow = args.stage3c_allowlist_json
    receipts.verify(allow, lock["expected_allowlist_sha256"])
    if getattr(args, "extra_check_allowlist_sha256", None) not in (
            None, lock["expected_allowlist_sha256"]):
        raise ValueError("Extra allowlist SHA-256 mismatch")
    entries = receipts.load(allow)
    if isinstance(entries, dict):
        allowed = {entries["panel_id"]} if "panel_id" in entries else set(entries)
    else:
        allowed = {entry["panel_id"] for entry in entries}
    if missing := set(panels) - allowed:
        raise ValueError(f"Panels absent from allowlist: {sorted(missing)}")
    read_pinned_json(args.roster_json, "roster_sha256", lock["expected_roster_sha256"])
    read_pinned_json(args.frozen_predictions_json, "freeze_sha256", lock["expected_freeze_sha256"])


def _split_digests(panel, hashes):
    digests = {}
    for name in SPLIT_FILES:
        key = f"{panel}/{name}"
        digest = hashes.get(key)
        if not isinstance(digest, str) or not re.fullmatch("[0-9a-f]{64}", digest):
            raise ValueError(f"Missing or invalid manifest SHA-256 for {key}")
        digests[name] = digest
    return digests


def _child_rss_mb():
    if os.name == "posix":
        import resource
        rss = resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss
        return rss / (2**20 if sys.platform == "darwin" else 1024)


def _run(command, threads, log):
    env = dict(os.environ, **{name: str(threads) for name in THREAD_VARS})
    start = perf_counter()
    result = subprocess.run(command, env=env, capture_output=True, text=True,
                            encoding="utf-8", errors="replace")
    log.update(wall_seconds=perf_counter() - start, child_peak_rss_mb=_child_rss_mb(),
               exit_code=result.returncode, stdout_tail=result.stdout[-4000:],
               stderr_tail=result.stderr[-4000:])
    if result.returncode:
        log.update(stdout=result.stdout, stderr=result.stderr)
        raise RuntimeError(f"Runner exited {result.returncode}: {log['stderr_tail']}")


def _repeat(flag, values):
    return [item for value in values for item in (flag, str(value))]


def _runner_inputs(args, lock):
    return [*_repeat("--splits-root", args.splits_root), "--roster-json", str(args.roster_json),
            "--frozen-predictions-json", str(args.frozen_predictions_json),
            "--expected-freeze-sha256", lock["expected_freeze_sha256"]]


def _run_panel(args):
    from scripts.v2.run_phase2c_prescale_diagnostics import _split_root

    folder, panel = args.release_dir, args.panel
    lock = _release(folder)
    if panel not in lock["expected_panels"]:
        raise ValueError(f"Unexpected panel {panel}")
    output = args.out_dir / f"mechanistic_{panel}.json"
    custody = folder / f"custody_{panel}.json"
    _must_be_new(output)
    _must_be_new(custody)
    _verify_inputs(args, lock, [panel])
    hashes = _split_digests(panel, receipts.load(args.manifest_path)["sha256"])
    root = _split_root(panel, args.splits_root)
    for name in ("train.npz", "meta.npz"):
        receipts.verify(root / panel / name, hashes[name])

    log = dict(_identity(lock), panel=panel, started_at_utc=_utc(), threads=args.threads)
    write_once(folder / f"attempt_{panel}.lock", log)
    try:
        # The frozen runner uses overwrite-capable writes. Give it a private destination.
        args.out_dir.mkdir(parents=True, exist_ok=True)
        with TemporaryDirectory(dir=args.out_dir) as stage:
            _run([args.python_exe, str(ROOT / "scripts/v2/run_phase2c_prescale_diagnostics.py"),
                  "--mode", "mechanistic", "--panels", panel, "--allow-l2", "--sparse-layers",
                  "--threads", str(args.threads), "--manifest-path", str(args.manifest_path),
                  "--stage3c-allowlist-json", str(args.stage3c_allowlist_json),
                  *_runner_inputs(args, lock), "--out-dir", stage], args.threads, log)
            data = (Path(stage) / output.name).read_bytes()
            digest = sha256(data).hexdigest()
            result = json.loads(data)
            if result.get("panel", result.get("panel_id")) != panel:
                raise ValueError(f"Wrong mechanistic panel for {panel}")
            write_once(output, data)
        log.update(mech_json_path=str(output.resolve()), mech_json_sha256=digest,
                   mech_json_bytes=len(data), completed_at_utc=_utc(),
                   peak_rss_mb=result.get("peak_rss_mb", log["child_peak_rss_mb"]))
        write_once(custody, log)
        return log
    except Exception as exc:
        write_once(folder / f"attempt_{panel}_failed.json",
                   dict(log, error=str(exc), failed_at_utc=_utc()))
        raise


def _verify_custody(args, lock):
    identity = _identity(lock)
    expected = set(lock["expected_panels"])
    overrides = {}
    for mapping in args.mech_json_override:
        panel, _, path = mapping.partition("=")
        if panel not in expected or panel in overrides or not path:
            raise ValueError(f"Invalid or duplicate mechanistic override: {mapping}")
        overrides[panel] = Path(path)

    records = {}
    for path in args.custody_json:
        record = receipts.load(path)
        panel = record["panel"]
        if panel in records or panel not in expected:
            raise ValueError(f"Unexpected or duplicate custody panel: {panel}")
        for field, value in identity.items():
            if record.get(field) != value:
                raise ValueError(f"{panel}: custody {field} mismatch")
        records[panel] = record
    if missing := expected - records.keys():
        raise ValueError(f"Missing custody panels: {sorted(missing)}")

    paths, hashes = [], {}
    for panel in lock["expected_panels"]:
        record = records[panel]
        path = overrides.get(panel) or Path(record["mech_json_path"])
        digest = record["mech_json_sha256"]
        if receipts.digest(path) != digest:
            raise ValueError(f"{panel}: mechanistic custody SHA-256 mismatch")
        paths.append(path)
        hashes[panel] = digest
    return paths, hashes


def _score_suite(args):
    from scripts.v2.build_stage3b_roster_and_crosswalk import load_manifests

    folder, output = args.release_dir, args.out_json
    lock = _release(folder)
    _must_be_new(output)
    identity = _identity(lock)
    write_once(folder / "score_attempt.lock", dict(identity, started_at_utc=_utc()))
    _verify_inputs(args, lock, lock["expected_panels"])
    paths, hashes = _verify_custody(args, lock)
    manifests = load_manifests(args.manifest)
    for panel in lock["expected_panels"]:
        _split_digests(panel, manifests.get(panel, (None, {}))[1])

    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=output.parent) as stage:
        staged = Path(stage) / output.name
        _run([args.python_exe, str(ROOT / "scripts/v2/run_stage3b_blind_freeze.py"), "score",
              *_repeat("--manifest", args.manifest), *_runner_inputs(args, lock),
              *_repeat("--mech-json", paths), "--out-json", str(staged)], lock["threads"], {})
        write_once(output, staged.read_bytes())
    completed = dict(identity, out_json=str(output.resolve()), out_json_sha256=receipts.digest(output),
                     per_panel_custody_hashes=hashes, completed_at_utc=_utc())
    write_once(folder / "release_completed.json", completed)
    return completed


def _reject_l2(name):
    if re.search("L2|N10000", str(name), re.IGNORECASE):
        raise ValueError(f"L2 artifact forbidden in D4 anchors: {name}")


def _verify_anchor_tree(root, manifests):
    # Check staged manifests even if the operator only supplied the L0 subset.
    paths = set(manifests)
    for entry in root.rglob("*"):
        if entry.is_dir():
            _reject_l2(entry.name)
        elif "manifest" in entry.name.lower() and entry.suffix.lower() == ".json":
            paths.add(entry)
    for path in paths:
        _reject_l2(path.name)
        data = receipts.load(path)
        for name in data.get("sha256", {}):
            _reject_l2(name)
        panels = data.get("panels", {})
        for panel in panels:
            _reject_l2(panel)
        records = panels.values() if isinstance(panels, dict) else ()
        for record in (data, *records):
            for key in ("panel", "panel_id", "level"):
                _reject_l2(record.get(key))


def _feeder_groups(path):
    import numpy as np

    with np.load(path, allow_pickle=False) as meta:
        info = json.loads(meta["metadata_json"].item()) if "metadata_json" in meta else {}
        for key in ("voltage_group_ids", "group_ids"):
            groups = meta[key].tolist() if key in meta else info.get(key)
            if groups:
                return len(set(groups))
    raise ValueError(f"Missing voltage_group_ids or group_ids in {path}")


def _verify_anchors(args):
    from scripts.v2.build_stage3b_roster_and_crosswalk import load_manifests
    from scripts.v2.run_phase2c_prescale_diagnostics import _split_root

    _must_be_new(args.out_json)
    _verify_anchor_tree(args.anchors_root, args.manifest)
    manifests = load_manifests(args.manifest)
    panels = {}
    for panel in args.panels:
        _reject_l2(panel)
        folder = _split_root(panel, [args.anchors_root]) / panel
        files = _split_digests(panel, manifests.get(panel, (None, {}))[1])
        for name, digest in files.items():
            receipts.verify(folder / name, digest)
        panels[panel] = dict(sha256=files)
        if panel == "feederbw_4ch_p_mean":
            panels[panel]["group_count"] = _feeder_groups(folder / "meta.npz")
    return dict(panels=panels, verified_at_utc=_utc())


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(required=True)
    ledger = commands.add_parser("verify-remote-ledger")
    init = commands.add_parser("init-release")
    run = commands.add_parser("run-panel")
    score = commands.add_parser("score-suite")
    anchors = commands.add_parser("verify-d4-anchors")
    ledger.set_defaults(action=_verify_ledger)
    init.set_defaults(action=_init_release)
    run.set_defaults(action=_run_panel)
    score.set_defaults(action=_score_suite)
    anchors.set_defaults(action=_verify_anchors)

    ledger.add_argument("--remote-root", type=Path, required=True)
    ledger.add_argument("--ledger-txt", type=Path, required=True)
    ledger.add_argument("--expected-export-sha256", default=EXPECTED_EXPORT_SHA256)
    ledger.add_argument("--expected-primary-freeze-sha256", default=EXPECTED_PRIMARY_FREEZE_SHA256)
    ledger.add_argument("--expected-retro-freeze-sha256", default=EXPECTED_RETRO_FREEZE_SHA256)
    ledger.add_argument("--out-json", type=Path)
    for command in (ledger, init):
        command.add_argument("--expected-roster-sha256", default=EXPECTED_ROSTER_SHA256)
        command.add_argument("--expected-allowlist-sha256", default=EXPECTED_ALLOWLIST_SHA256)
    for command in (init, run, score):
        command.add_argument("--release-dir", type=Path, required=True)
    for command in (init, run):
        command.add_argument("--threads", type=int, default=1)
    init.add_argument("--release-id", required=True)
    init.add_argument("--suite", choices=SUITES, required=True)
    init.add_argument("--panels", type=_panels)
    init.add_argument("--expected-freeze-sha256")
    init.add_argument("--code-commit")
    for command in (run, score):
        command.add_argument("--splits-root", type=Path, action="append", required=True)
        command.add_argument("--roster-json", type=Path, required=True)
        command.add_argument("--stage3c-allowlist-json", type=Path, required=True)
        command.add_argument("--frozen-predictions-json", type=Path, required=True)
        command.add_argument("--python-exe", default=sys.executable)
    run.add_argument("--panel", required=True)
    run.add_argument("--manifest-path", type=Path, required=True)
    run.add_argument("--out-dir", type=Path, required=True)
    run.add_argument("--extra-check-allowlist-sha256")
    for command in (score, anchors):
        command.add_argument("--manifest", type=Path, action="append", required=True)
        command.add_argument("--out-json", type=Path, required=True)
    score.add_argument("--custody-json", type=Path, action="append", required=True)
    score.add_argument("--mech-json-override", action="append", default=[])
    anchors.add_argument("--anchors-root", type=Path, required=True)
    anchors.add_argument("--panels", type=_panels, default=ANCHORS)

    args = parser.parse_args(argv)
    if getattr(args, "threads", 1) < 1:
        parser.error("Expected positive --threads")
    if args.action == _verify_anchors:
        result = _verify_anchors(args)
        write_once(args.out_json, result)
    else:
        # Only the frozen child may open L2 validation after reconciling its design.
        with no_validation_reads():
            result = args.action(args)
            if args.action == _verify_ledger and args.out_json:
                write_once(args.out_json, result)
    print(json.dumps(result, allow_nan=False))


if __name__ == "__main__":
    main()
