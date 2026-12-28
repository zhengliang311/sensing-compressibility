"""Single-role E1 jobs on immutable, custodian-staged station-year extracts.

The scheduleurm job receives one read-only data mount, its separate input
manifest, a shared release journal and a new output directory. Only the
evaluation job receives the externally committed forecast directory.
"""

from base64 import b64encode
from concurrent.futures import ProcessPoolExecutor
import csv
from dataclasses import dataclass
from datetime import datetime, timezone
import errno
from hashlib import sha256
from io import BytesIO, StringIO
import json
from math import ceil
import os
from pathlib import Path
import platform
import re
import socket
import stat
import subprocess
import sys
from types import SimpleNamespace
import zlib

import numpy as np
import scipy

from scripts.v2 import verify_phase2d_preregistration as pins
from . import phase2a as a, phase2c_controls as pc, placement as pl, representation as rep
from . import phase2d_e1_harness as e1, phase2d_registry as registry, scaling_protocol as sc
from .decoders import conditional_predict
from .phase2d_adapter import FrozenStage3BAdapter, STAGE3B_FREEZE_SHA256

UNIT = e1.SPEC["source"]["panel_id"]
RELEASE = registry.RELEASE_ID
VARIABLES = e1.VARIABLES
LAYERS = ("physical", "pearson", "mutual_information", "lag", "stability")
INFEASIBLE = "infeasible_insufficient_common_sites"
_STATION_YEAR = re.compile(r"GHCNh_(AS[A-Za-z0-9-]{9})_([0-9]{4})\.(psv|parquet|jsonl)")


def _now():
    return datetime.now(timezone.utc).isoformat()


def environment():
    import pyarrow
    return f"python={platform.python_version()},numpy={np.__version__},scipy={scipy.__version__},pyarrow={pyarrow.__version__}"


def _read_json(path):
    path = Path(path)
    if path.suffix.lower() != ".json":
        raise ValueError("Expected JSON metadata")
    return json.loads(path.read_text(encoding="utf-8"))


def _write(path, payload):
    with path.open("xb") as f:
        data = sc._canonical_json(payload)
        f.write(data)
        f.flush()
        os.fsync(f.fileno())
    return sha256(data).hexdigest()


@dataclass(frozen=True)
class Dispatch:
    role: str
    unit_id: str
    job_id: str
    attempt_id: str
    code_ref: str
    environment: str
    journal_path: Path
    prior_journal_sha256: str | None
    inputs_manifest: Path
    inputs_ref: str
    out_dir: Path
    rehearsal_mode: bool = False
    recovery_of: str | None = None
    custodian_authority_json: Path | None = None
    stage_grant_json: Path | None = None
    expected_stage_grant_sha256: str | None = None

    def verify(self, role, *, stage_dir=None, expected_stage3b_sha256=None):
        receipt = pins.check_e1_spec()
        if receipt.get("access") != "sealed":
            raise ValueError("PHASE2D_DATA_ACCESS: SEALED (unapproved specification access state)")
        supplied = (self.custodian_authority_json, self.stage_grant_json, self.expected_stage_grant_sha256)
        needs_grant = not self.rehearsal_mode or any(value is not None for value in supplied)
        if needs_grant and None in supplied:
            raise ValueError("PHASE2D_DATA_ACCESS: SEALED")
        if (role not in ("train", "eval") or self.unit_id != UNIT or self.role != role
                or not self.job_id or not self.attempt_id):
            raise ValueError("Unregistered E1 unit, job or stage")
        if self.rehearsal_mode and any(Path(p).resolve().is_relative_to(pins.ROOT)
                                       for p in (self.out_dir, self.journal_path, self.inputs_manifest)):
            raise ValueError("Rehearsal paths must be outside the repository")
        head = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=pins.ROOT,
                                       encoding="utf-8").strip()
        if self.code_ref != head or self.environment != environment():
            raise ValueError("Unapproved code ref or environment")
        commitments = dict(registry=pins.REGISTRY_SHA256, spec=pins.SPEC_SHA256,
                           document=pins.DOCUMENT_SHA256, stage3b=STAGE3B_FREEZE_SHA256,
                           code_ref=head, environment=self.environment, rehearsal=self.rehearsal_mode)
        grant, evidence = {}, {}
        if needs_grant:
            grant, evidence = self._verify_stage_grant(
                role, commitments, stage_dir=stage_dir, expected_stage3b_sha256=expected_stage3b_sha256)
        if not self.rehearsal_mode:
            subprocess.run(["git", "diff", "--exit-code", "--quiet", head, "--",
                            "sensingcompress/v2", "scripts/v2"], cwd=pins.ROOT, check=True)
        return commitments, grant, evidence

    def _verify_stage_grant(self, role, commitments, *, stage_dir=None, expected_stage3b_sha256=None):
        """Check the custodian's active role before reading the grant or any stage inputs."""
        # Reject paths inside the mount before even looking up the proposed files.
        mount = Path(os.path.abspath(stage_dir)) if stage_dir is not None else None
        output = self.out_dir.resolve()
        for path in (self.custodian_authority_json, self.stage_grant_json):
            if mount is not None and Path(os.path.abspath(path)).is_relative_to(mount):
                raise ValueError("Custodian authority and grant must be outside stage and output")
            resolved = path.resolve()
            if (resolved.is_relative_to(output) or (mount is not None and resolved.is_relative_to(mount))
                    or path.is_symlink() or not path.is_file()):
                raise ValueError("Custodian authority and grant must be regular files outside stage and output")

        authority_bytes = self.custodian_authority_json.read_bytes()
        authority_sha = sha256(authority_bytes).hexdigest()
        authority = json.loads(authority_bytes)
        if (not isinstance(authority, dict)
                or authority.get("authority_version") != "phase2d_custodian_authority_v1"
                or authority.get("release_id") != RELEASE or authority.get("unit_id") != UNIT
                or authority.get("synthetic") is not self.rehearsal_mode):
            raise ValueError("Invalid custodian authority")
        grants_map = authority.get("authorized_grants")
        if not isinstance(grants_map, dict) or not set(grants_map) <= {"train", "eval"}:
            raise ValueError("Invalid custodian grant roles")
        anchored_sha = grants_map.get(role)
        if anchored_sha is None:
            raise ValueError(f"PHASE2D_DATA_ACCESS: SEALED (role {role!r} not authorized by custodian)")
        for digest in grants_map.values():
            if digest is not None:
                e1._require_digest(digest, "Custodian grant")
        if anchored_sha != self.expected_stage_grant_sha256:
            raise ValueError("Stage grant SHA-256 not anchored by custodian")

        grant_bytes = self.stage_grant_json.read_bytes()
        grant_sha = sha256(grant_bytes).hexdigest()
        grant = json.loads(grant_bytes)
        if grant_sha != self.expected_stage_grant_sha256 or sc.canonical_sha256(grant) != grant_sha:
            raise ValueError("Stage grant SHA-256 or canonical bytes mismatch")
        stage = "tier1a_train_only" if role == "train" else "tier1c_eval_only"
        if (not isinstance(grant, dict) or grant.get("grant_version") != "phase2d_stage_grant_v1"
                or grant.get("status") != "authorized" or grant.get("release_id") != RELEASE
                or grant.get("unit_id") != UNIT or grant.get("synthetic") is not self.rehearsal_mode
                or grant.get("allowed_role") != role or grant.get("stage") != stage):
            raise ValueError("Invalid custodian stage grant or role")
        registry._required(grant, "issued_at", "expires_at")
        issued, expires = e1._utc(grant["issued_at"]), e1._utc(grant["expires_at"])
        if not issued <= e1._utc(_now()) <= expires:
            raise ValueError("Stage grant outside its validity window")

        expected = dict(code_ref=commitments["code_ref"], environment=commitments["environment"],
                        registry_sha256=commitments["registry"], spec_sha256=commitments["spec"],
                        document_sha256=commitments["document"], authorized_host=socket.gethostname(),
                        authorized_job_id=self.job_id, expected_prior_journal_sha256=self.prior_journal_sha256,
                        authorized_inputs_ref=self.inputs_ref)
        if role == "train":
            expected.update(source_years=[2018, 2019, 2020, 2021], prohibited_years=[2022, 2023, 2024])
        else:
            expected.update(source_years=[2022, 2023, 2024])
            registry._required(grant, "train_attempt_id")
            for key in ("forecast_sha256", "freeze_receipt_sha256", "train_journal_sha256"):
                e1._require_digest(grant.get(key), key)
        for key, value in expected.items():
            if key not in grant or grant[key] != value:
                raise ValueError(f"Stage grant mismatch for {key}")
        stage3b = e1._require_digest(grant.get("stage3b_freeze_sha256"), "Stage 3B grant")
        stage3b_pin = expected_stage3b_sha256 or commitments["stage3b"]
        if ((not self.rehearsal_mode and stage3b != STAGE3B_FREEZE_SHA256)
                or (expected_stage3b_sha256 is not None and stage3b != stage3b_pin)):
            raise ValueError("Stage 3B grant digest mismatch")
        evidence = dict(custodian_authority_sha256=authority_sha, stage_grant_sha256=grant_sha,
                        stage=grant["stage"], allowed_role=grant["allowed_role"],
                        issued_at=grant["issued_at"], expires_at=grant["expires_at"])
        return grant, evidence

    def reserve(self, journal, inputs, *, can_read_outcomes, **links):
        attempt = dict(role=self.role, unit_id=UNIT, job_id=self.job_id, host=socket.gethostname(),
                       process_id=str(os.getpid()), release_id=RELEASE, attempt_id=self.attempt_id,
                       started_at=_now(), can_read_outcomes=can_read_outcomes,
                       environment=self.environment, code_ref=self.code_ref, inputs_ref=inputs, **links)
        if self.recovery_of:
            attempt.update(recovery_of=self.recovery_of, byte_identical_recovery=True)
        journal.reserve_attempt(attempt, prior_journal_sha256=self.prior_journal_sha256)

    def finish(self, journal, status, **fields):
        return journal.finalize_attempt(self.attempt_id, status=status,
                                        prior_journal_sha256=journal.snapshot()["journal_sha256"],
                                        **fields)

    def failed(self, journal, exc):
        self.finish(journal, "failed", ended_at=_now(),
                    failure_reason="technical" if isinstance(exc, OSError) else "nontechnical",
                    affected_outcomes=[f"{self.role}: {type(exc).__name__}: {exc}"])


def _authorize_inputs(job, catalog=None):
    """Check the independent metadata and all source grants before any object access."""
    m = _read_json(job.inputs_manifest)
    if (sc.canonical_sha256(m) != job.inputs_ref or m.get("role") != job.role
            or m.get("synthetic") is not job.rehearsal_mode or m.get("unit_id") != UNIT
            or not m.get("archive_vintage") or not m.get("files")
            or m.get("units") != {v: e1.SPEC["variables"][v]["unit"] for v in VARIABLES}):
        raise ValueError("Wrong input manifest, vintage, units, synthetic status or role")
    if job.role == "train":
        catalog = m.get("catalog")
        if not catalog:
            raise ValueError("Missing training-only station epochs")
    elif "catalog" in m:
        raise ValueError("Evaluation cannot replace the training catalog")
    aliases, _ = e1._station_index(catalog)
    grants = registry.load_registry(pins.REGISTRY)
    authorize = (registry.authorize_phase2d_training_request if job.role == "train"
                 else registry.authorize_phase2d_request)
    start, end = map(e1._utc, e1.SPEC[job.role])
    indexed = {}
    for entry in m["files"]:
        filename = entry["filename"]
        match = _STATION_YEAR.fullmatch(filename)
        if not match or (match[3] == "jsonl" and not job.rehearsal_mode):
            raise ValueError("Expected a single station-year object in an approved format")
        station, year = match[1], int(match[2])
        if (station not in aliases or not start.year <= year <= end.year
                or (station, year) in indexed or
                any(e1._utc(entry[k]).year != year for k in ("min_ts", "max_ts"))):
            raise ValueError("Unregistered station, duplicate object or mixed station-year extent")
        indexed[station, year] = entry
        for v in VARIABLES:
            request = dict(provider="noaa", product_version=e1.SPEC["source"]["product_version"],
                           panel_id=UNIT, role=job.role, time_convention="UTC",
                           purpose="training" if job.role == "train" else "strict_confirmation",
                           quantity=v, unit=m["units"][v], station_ids=[station],
                           inclusive_date_start=f"{year}-01-01", inclusive_date_end=f"{year}-12-31",
                           min_ts=entry["min_ts"], max_ts=entry["max_ts"],
                           source_sha256=entry["source_sha256"])
            authorize(grants, request, expected_registry_sha256=pins.REGISTRY_SHA256)
    return m, catalog, indexed


def _check_physical_columns(names, source):
    if (not names or len(set(names)) != len(names)
            or any(not name or name != name.strip() for name in names)):
        raise ValueError(f"Duplicate or blank physical column name in GHCNh {source}")


def _jsonl_record(pairs):
    row = {}
    for name, value in pairs:
        if not name or name != name.strip() or name in row:
            raise ValueError("Duplicate or blank key in GHCNh JSONL record")
        row[name] = value
    return row


def _records(data, filename):
    if filename.endswith(".parquet"):
        import pyarrow as pa
        import pyarrow.parquet as pq

        def _is_disallowed_arrow_type(dtype):
            return (pa.types.is_nested(dtype) or pa.types.is_binary(dtype)
                    or pa.types.is_large_binary(dtype) or pa.types.is_fixed_size_binary(dtype)
                    or (hasattr(pa.types, "is_binary_view") and pa.types.is_binary_view(dtype))
                    or (pa.types.is_dictionary(dtype) and _is_disallowed_arrow_type(dtype.value_type)))

        pf = pq.ParquetFile(BytesIO(data))
        schema = pf.schema_arrow
        _check_physical_columns(list(schema.names), "Parquet schema")
        for field in schema:
            if _is_disallowed_arrow_type(field.type):
                raise ValueError(f"Nested or binary GHCNh Parquet column: {field.name}")
        for batch in pf.iter_batches(use_threads=False):
            for row in batch.to_pylist():
                if isinstance(row.get("DATE"), datetime):
                    if row["DATE"].tzinfo is None:
                        raise ValueError("Expected an explicit UTC report timestamp")
                    row["DATE"] = row["DATE"].isoformat()
                yield row
    elif filename.endswith(".psv"):
        reader = csv.reader(StringIO(data.decode("utf-8")), delimiter="|")
        header = next(reader, [])
        _check_physical_columns(header, "PSV header")
        for values in reader:
            if len(values) != len(header):
                raise ValueError("Malformed GHCNh PSV row width")
            yield dict(zip(header, values))
    else:
        for line in data.splitlines():
            yield json.loads(line, object_pairs_hook=_jsonl_record)


def _reports(directory, key, entry, role, file_number, aliases, locations):
    data = (directory / entry["filename"]).read_bytes()
    if sha256(data).hexdigest() != entry["source_sha256"]:
        raise ValueError("Station-year raw byte SHA-256 mismatch")
    station, year = key
    low, high = map(e1._utc, (entry["min_ts"], entry["max_ts"]))
    cutoff = e1.TRAIN_END if role == "train" else e1.EVAL_END
    first, last = high, low
    count = 0
    for count, raw in enumerate(_records(data, entry["filename"]), 1):
        row = e1.normalize_ghcnh_v110_row(raw)
        stamp = e1._parse_ghcnh_date(row["time"])
        if row["station_id"] != station or stamp.year != year or not low <= stamp <= high:
            raise ValueError("Station or timestamp outside authorized station-year")
        e1.validate_row_epoch_coordinates(row, aliases, locations)
        first, last = min(first, stamp), max(last, stamp)
        if stamp <= cutoff:
            row["file_row"] = (file_number, count)
            yield row
    if not count or (first, last) != (low, high):
        raise ValueError("Unverified station-year extent")


def _site_reports(task):
    directory, role, site, epochs, sources = task
    aliases, locations = e1._station_index(epochs)
    rows = (row for key, entry, number in sources
            for row in _reports(directory, key, entry, role, number, aliases, locations))
    selected = {}
    aligned = e1.align_reports(epochs, rows, role=role, lineage=selected)
    # One-based source and raw row recover epoch, time and QC from the frozen
    # file manifest without copying the original reports. Zero means no report.
    ticks = e1.TRAIN_TICKS if role == "train" else e1.EVAL_TICKS
    lineage = np.zeros((ticks, 2), dtype="<u4")
    for (_, t), loc in selected.items():
        lineage[t] = loc
    return site, aligned, b64encode(zlib.compress(lineage.tobytes())).decode("ascii")


def _calibrate_g3(train, selection, design, final_fit, orders, variable):
    """Replay D1 on the cutoff cohort, fitting only pre-origin observations at each step."""
    calendar = e1.service_calendar()["calibration"]
    width = e1.G3["block_days"] * e1.PER_DAY
    warmup = calendar[0][0] - e1.G3["block_days"]*e1.DAY
    start = (warmup-e1.TRAIN_START.date()).days * e1.PER_DAY
    if (len(train.y) != e1.TRAIN_TICKS or train.mask.shape != train.y.shape
            or selection["selection_stops"][-1] > start):
        raise ValueError("G3 requires training-only inputs and model selection before the replay warm-up")
    sites = design["physical_sites"]
    position = {s: i for i, s in enumerate(sites)}
    rotations = design["rotations"]
    layouts = e1.G3["layouts"]
    pools = [np.array([position[s] for s in r["geometry_order"]]) for r in rotations]
    held = [np.array([position[s] for s in r["held_site_ids"]]) for r in rotations]
    budgets = sc.canonical_budget_grid(len(pools[0]))["effective_budgets"]
    history = [[] for _ in rotations]
    records = [[] for _ in rotations]

    def predict(fit, stop, r, ranking):
        raw, draws = a._predict(fit, train.mask[:stop], held[r], ranking, history[r], layouts=layouts)
        if any(np.ma.is_masked(raw[name][pc.pf.REPLAY]) for name in layouts):
            raise ValueError("G3 historical D1 replay missing a registered budget")
        return {name: {p: raw[name][p] for p in pc.PREDICTORS} for name in layouts}, draws

    for begin, end in [(warmup, calendar[0][0]), *calendar]:
        stop = start + width
        fit = a._refit(train, start, selection)
        fit.decoder = fit.cov.std
        activity = pc._activity(train, start, width)
        for r, pool in enumerate(pools):
            ranking = a._rank(fit, pool, budgets, layouts=layouts)
            if a._budgets(ranking) != budgets:
                raise ValueError("G3 earlier training prefix cannot realize the full candidate grid")
            record = dict(start=begin, end=end, fit_end=start, hold_end=stop, budgets=budgets,
                          activity=activity, orders=ranking["orders"])
            if history[r]:
                raw, draws = predict(fit, start, r, ranking)
                record.update(raw=raw, mask_draws=draws)
            scores = {m: a._curve(fit, train.y[start:stop], train.mask[start:stop],
                                  held[r], ranking["orders"][m], budgets) for m in layouts}
            cells = scores[layouts[0]][0]["cells"]
            if not cells:
                raise ValueError("G3 replay warm-up and each calibration window require held observations")
            actual = {m: np.array([row["rmse"] for row in scores[m]]) for m in layouts}
            record.update(cells=cells, actual=actual)
            if history[r]:
                record["log_ratio"] = {
                    m: {p: np.log((actual[m]+1e-12)/(raw[m][p]+1e-12)) for p in pc.PREDICTORS}
                    for m in layouts}
            history[r].append((budgets, scores))
            records[r].append(record)
        start = stop

    activity = pc._activity(train, start, width)
    policies, audit = [], []
    for r, rotation in enumerate(rotations):
        installed = {m: np.asarray(orders[r][m][0] if m == "random" else orders[r][m], int) for m in layouts}
        ranking = dict(orders=installed, budgets=[pl.budget_record(b, len(pools[r])) for b in budgets])
        raw, draws = predict(final_fit, start, r, ranking)
        warm, *origins = records[r]
        policies.append(e1.freeze_g3_policies(
            origins, raw, budgets, rotation["training_scales"][variable], activity,
            selection["decoder_covariance"]["weight"], n_candidates=len(pools[r]), variable=variable,
            rotation=r, held_site_ids=rotation["held_site_ids"], candidate_site_ids=rotation["geometry_order"],
            installation_orders={m: [sites[i] for i in installed[m]] for m in layouts}))
        for record in records[r]:
            record.update(start=record["start"].isoformat(), end=record["end"].isoformat())
        audit.append(dict(rotation=r, warmup=warm, origins=origins, raw=raw, mask_draws=draws, activity=activity))
    return policies, json.loads(sc._canonical_json(audit))


def _g3_observations(design, y, fit, variable, rotation, orders, squared_errors):
    """Issue all 38 physical-service curves on the actual ordered installation prefixes."""
    sites = design["physical_sites"]
    position = {s: i for i, s in enumerate(sites)}
    row = design["rotations"][rotation]
    held = np.array([position[s] for s in row["held_site_ids"]])
    candidates = row["geometry_order"]
    budgets = sc.canonical_budget_grid(len(candidates))["effective_budgets"]
    installed = {m: np.asarray(orders[rotation][m][0] if m == "random" else orders[rotation][m], int)
                 for m in e1.G3["layouts"]}
    prefixes = {m: sc.canonical_sha256([sites[i] for i in order[:max(budgets)]])
                for m, order in installed.items()}
    held_digest = sc.canonical_sha256(row["held_site_ids"])
    pool_digest = sc.canonical_sha256(candidates)
    target_mask = np.isfinite(y[:, held])
    calendar = e1.service_calendar()
    observations, windows = {}, {}
    for key in [*calendar["evaluation"], calendar["partial"], calendar["shift"]]:
        start, stop = [(d-e1.EVAL_START.date()).days * e1.PER_DAY for d in key]
        windows[key] = slice(start, stop)
        mask = target_mask[start:stop]
        if not mask.any():
            raise InsufficientTargets(f"No held observations for {variable} rotation {rotation} in {key}")
        observations[key] = dict(
            variable=variable, rotation=rotation, budgets=budgets, window=key,
            training_scale=row["training_scales"][variable],
            held_site_ids_sha256=held_digest, candidate_site_ids_sha256=pool_digest,
            installation_prefix_sha256=prefixes, target_mask_sha256=sc.canonical_sha256(mask),
            curves={m: [] for m in installed})
    for layout, order in installed.items():
        for j, b in enumerate(budgets, 1):  # Level 1 retains the leading zero anchor.
            residuals = (_squared(y, fit, held, order[:b]) if layout == "random"
                         else squared_errors[variable, layout, rotation][j])
            if not np.array_equal(np.isfinite(residuals), target_mask):
                raise ValueError("G3 realized D1 target mask differs from observed held-site availability")
            for key, window in windows.items():
                rmse = np.sqrt(np.nanmean(residuals[window], dtype=float))
                observations[key]["curves"][layout].append(float(rmse))
    return observations


def _extract(directory, role, catalog, indexed):
    expected = {entry["filename"] for entry in indexed.values()}
    actual = {p.name for p in directory.iterdir()}
    if actual != expected:
        raise ValueError("Stage directory must contain exactly the granted station-year files")
    by_site, objects = {}, {}
    for epoch in catalog:
        by_site.setdefault(epoch["physical_site_id"], []).append(epoch)
    sources = sorted(indexed)
    aliases, _ = e1._station_index(catalog)
    for i, key in enumerate(sources, 1):
        objects.setdefault(aliases[key[0]], []).append((key, indexed[key], i))
    tasks = [(directory, role, s, by_site[s], records) for s, records in sorted(objects.items())]
    observations, lineage = {}, {}
    workers = min(4, os.cpu_count() or 1, len(tasks)) if len(tasks) >= 12 else 1
    if workers == 1:
        parsed = map(_site_reports, tasks)
    else:
        with ProcessPoolExecutor(max_workers=workers) as pool:
            parsed = list(pool.map(_site_reports, tasks))
    for site, aligned, selection in parsed:
        observations.update(aligned)
        lineage[site] = selection
    return observations, dict(files=[indexed[k]["filename"] for k in sources],
                              format="zlib/base64 uint32-le [tick, (file,row)] one-based", selected=lineage)


def _mask(mask):
    return b64encode(np.packbits(mask, axis=None).tobytes()).decode("ascii")


def _cube(design, observations, ticks):
    missing = np.full((ticks, 3), np.nan)
    return np.stack([observations.get(s, missing) for s in design["physical_sites"]], axis=1)


def _verify_train_physical_isolation(train_dir, verify_inaccessible_paths,
                                     require_strict_posix_isolation: bool = False):
    """Inspect mount names and probe outcome access under the training process's own permissions."""
    if not verify_inaccessible_paths:
        raise ValueError("Physical isolation requires explicit inaccessible outcome/sentinel path probes")
    if require_strict_posix_isolation and (os.name != "posix" or os.geteuid() == 0):
        raise ValueError("Strict isolation requires a non-root POSIX training process")
    train_dir = Path(train_dir).resolve()
    readonly = (os.stat(train_dir).st_mode & 0o222) == 0 and not os.access(train_dir, os.W_OK)
    if require_strict_posix_isolation and not readonly:
        raise ValueError("Strict isolation requires a read-only training directory")
    # The input manifest lives outside the flat station-year mount.
    entries = list(train_dir.iterdir())
    files_readonly = bool(entries)
    for entry in entries:
        if entry.is_symlink() or not entry.is_file():
            raise ValueError("Training directory must be flat and contain only regular files")
        entry_readonly = (entry.stat().st_mode & 0o222) == 0 and not os.access(entry, os.W_OK)
        files_readonly = files_readonly and entry_readonly
        if require_strict_posix_isolation and not entry_readonly:
            raise ValueError("Strict isolation requires non-writable training files")
        match = _STATION_YEAR.fullmatch(entry.name)
        if not match or not e1.TRAIN_START.year <= int(match[2]) <= e1.TRAIN_END.year:
            raise ValueError(f"Training directory must contain only training station-year files: {entry}")

    probes = []
    for p in verify_inaccessible_paths:
        p = Path(p)
        try:
            st = os.lstat(p)
        except FileNotFoundError:
            probes.append(dict(path=str(p), exists=False, status="absent", readable=False))
            continue
        target = p
        if stat.S_ISDIR(st.st_mode):
            try:
                os.listdir(p)
            except PermissionError:
                # A directory may deny listing but still allow lookup by name.
                target = p / ".phase2d_access_probe"
            else:
                raise ValueError(f"Training process has read access to forbidden outcome path: {p}")
        try:
            with open(target, "rb"):
                raise ValueError(f"Training process has read access to forbidden outcome path: {p}")
        except PermissionError as exc:
            probes.append(dict(path=str(p), exists=True, status="permission_denied", errno=exc.errno,
                               mode_octal=oct(st.st_mode & 0o777), readable=False))
        except FileNotFoundError as exc:
            raise ValueError(f"Cannot verify denied access to forbidden outcome path: {p}") from exc

    denied = any(p["status"] == "permission_denied" and p["errno"] == errno.EACCES for p in probes)
    if require_strict_posix_isolation and not (denied and any(p["status"] == "absent" for p in probes)):
        raise ValueError("Strict isolation requires an absent evaluation mount and a denied inert sentinel")
    return dict(can_read_outcomes=False, probed_at=_now(), host=socket.gethostname(), process_id=str(os.getpid()),
                platform=sys.platform, uid=os.getuid() if hasattr(os, "getuid") else None,
                euid=os.geteuid() if hasattr(os, "geteuid") else None,
                gid=os.getgid() if hasattr(os, "getgid") else None,
                train_dir_real_path=str(train_dir), inaccessible_path_probes=probes,
                train_dir_readonly_verified=readonly, train_files_readonly_verified=files_readonly,
                os_permission_denied_verified=denied,
                all_probed_paths_inaccessible=all(not p["readable"] for p in probes))


def run_e1_train_stage(job, *, train_dir, frozen_suite_json, expected_stage3b_sha256=STAGE3B_FREEZE_SHA256,
                       verify_inaccessible_paths: tuple[Path, ...] = ()):
    commitments, grant, grant_evidence = job.verify(
        "train", stage_dir=train_dir, expected_stage3b_sha256=expected_stage3b_sha256)
    if expected_stage3b_sha256 != STAGE3B_FREEZE_SHA256 and not job.rehearsal_mode:
        raise ValueError("Synthetic coefficients require rehearsal mode")
    e1._require_digest(expected_stage3b_sha256, "Stage 3B")
    strict = (not job.rehearsal_mode and os.name == "posix") or grant.get("require_strict_posix_isolation") is True
    isolation = _verify_train_physical_isolation(train_dir, verify_inaccessible_paths,
                                                 require_strict_posix_isolation=strict)
    evidence = dict(physical_isolation=isolation, physical_isolation_receipt_sha256=sc.canonical_sha256(isolation))
    adapter = FrozenStage3BAdapter.from_frozen_suite(
        _read_json(frozen_suite_json), expected_freeze_sha256=expected_stage3b_sha256)
    journal = registry.CrossHostReleaseJournal(job.journal_path)
    identity = sc.canonical_sha256([commitments, job.inputs_ref, expected_stage3b_sha256])
    job.reserve(journal, identity, can_read_outcomes=isolation["can_read_outcomes"],
                grant_evidence=grant_evidence, **evidence)
    try:
        job.out_dir.mkdir(parents=True, exist_ok=False)
        _write(job.out_dir / "physical_isolation_receipt.json", isolation)
        inputs, catalog, indexed = _authorize_inputs(job)
        training, lineage = _extract(Path(isolation["train_dir_real_path"]), "train", catalog, indexed)
        design = e1.training_design(catalog, training)
        if design["status"] == INFEASIBLE:
            stop = dict(design, unit_id=UNIT, release_id=RELEASE, can_read_outcomes=False,
                        inputs_ref=job.inputs_ref, ended_at=_now(), **evidence)
            _write(job.out_dir / "infeasibility_receipt.json", stop)
            job.finish(journal, INFEASIBLE, ended_at=stop["ended_at"])
            return stop
        forecast = _freeze(design, training, catalog, adapter, job.rehearsal_mode)
        ended = _now()
        # Only the invariant isolation assertions belong in the frozen forecast.
        forecast.update(release_id=RELEASE, unit_id=UNIT, commitments=commitments,
                        inputs=inputs, lineage=lineage, design=design,
                        physical_isolation={k: isolation[k] for k in
                                            ("can_read_outcomes", "all_probed_paths_inaccessible")})
        digest = _write(job.out_dir / "freeze_manifest.json", forecast)
        receipt = dict(release_id=RELEASE, unit_id=UNIT, forecast_sha256=digest,
                       level1_sha256=forecast["level1"]["freeze_sha256"],
                       g3_sha256=[sc.canonical_sha256(x) for x in forecast["g3"]],
                       stage3b_sha256=expected_stage3b_sha256)
        receipt_sha = _write(job.out_dir / "freeze_receipt.json", receipt)
    except BaseException as exc:
        job.failed(journal, exc)
        raise
    links = dict(forecast_sha256=digest, freeze_receipt_sha256=receipt_sha,
                 ended_at=ended, freeze_committed_at=_now())
    job.finish(journal, "completed", **links)
    return dict(status="completed", eligible_count=design["eligible_count"], **links, **evidence)


def _verify_frozen(job, journal, commitments, freeze_manifest, expected, attestation_json, grant):
    attempts = journal.snapshot()["attempts"]
    trains = [a for a in attempts if a["unit_id"] == UNIT and a["role"] == "train"]
    if not trains or trains[-1]["status"] != "completed":
        raise ValueError("Evaluation requires completed training")
    train = trains[-1]
    if expected != train["forecast_sha256"]:
        raise ValueError("External freeze manifest digest mismatch")
    path = Path(freeze_manifest)
    receipt_bytes = path.with_name("freeze_receipt.json").read_bytes()
    receipt = json.loads(receipt_bytes)
    if (sha256(receipt_bytes).hexdigest() != train["freeze_receipt_sha256"]
            or receipt["forecast_sha256"] != expected):
        raise ValueError("External freeze receipt mismatch")
    if grant and (grant["forecast_sha256"] != expected
                  or grant["freeze_receipt_sha256"] != train["freeze_receipt_sha256"]
                  or grant["train_attempt_id"] != train["attempt_id"]
                  or grant["train_journal_sha256"] != journal.completed_train_sha256(train["attempt_id"])
                  or grant["stage3b_freeze_sha256"] != receipt["stage3b_sha256"]):
        raise ValueError("Tier 1B freeze binding mismatch")
    raw = path.read_bytes()
    if sha256(raw).hexdigest() != expected:
        raise ValueError("Frozen manifest bytes changed")
    frozen = json.loads(raw)
    if (frozen["commitments"] != commitments or frozen["release_id"] != RELEASE
            or frozen["unit_id"] != UNIT or frozen["level1"]["source_freeze_sha256"] != receipt["stage3b_sha256"]
            or (not job.rehearsal_mode and receipt["stage3b_sha256"] != STAGE3B_FREEZE_SHA256)
            or [sc.canonical_sha256(x) for x in frozen["g3"]] != receipt["g3_sha256"]):
        raise ValueError("Forecast release or policy commitments differ")
    sc._verify_freeze_digest(frozen["level1"], receipt["level1_sha256"])
    att = _read_json(attestation_json)
    return frozen, receipt, dict(forecast_sha256=expected, freeze_receipt_sha256=train["freeze_receipt_sha256"],
                                 pre_score_attestation=att)


def run_e1_eval_stage(job, *, eval_dir, freeze_manifest, expected_freeze_manifest_sha256, attestation_json):
    commitments, grant, grant_evidence = job.verify("eval", stage_dir=eval_dir)
    journal = registry.CrossHostReleaseJournal(job.journal_path)
    frozen, receipt, links = _verify_frozen(job, journal, commitments, freeze_manifest,
                                            expected_freeze_manifest_sha256, attestation_json, grant)
    identity = sc.canonical_sha256([commitments, job.inputs_ref, receipt])
    # The journal grants the first outcome access. No evaluation mount listing,
    # input manifest or data object has been opened at this point.
    job.reserve(journal, identity, can_read_outcomes=True, first_outcome_access_at=_now(),
                grant_evidence=grant_evidence, **links)
    try:
        job.out_dir.mkdir(parents=True, exist_ok=False)
        sites = set(frozen["design"]["physical_sites"])
        roster = [s for s in frozen["inputs"]["catalog"] if s["physical_site_id"] in sites]
        inputs, _, indexed = _authorize_inputs(job, roster)
        evaluation, lineage = _extract(Path(eval_dir), "eval", roster, indexed)
        scoring_started_at = _now()
        journal.record_scoring_start(job.attempt_id, score_start=scoring_started_at,
                                     prior_journal_sha256=journal.snapshot()["journal_sha256"])
        result = _score(frozen, receipt, evaluation)
        result.update(release_id=RELEASE, unit_id=UNIT, inputs=inputs, lineage=lineage,
                      forecast_sha256=receipt["forecast_sha256"], scoring_started_at=scoring_started_at)
        report = _write(job.out_dir / "evaluation.json", result)
    except BaseException as exc:
        job.failed(journal, exc)
        raise
    job.finish(journal, "completed", evaluation_sha256=report, ended_at=_now())
    return dict(status="completed", evaluation_sha256=report,
                transfer_passed=result["level1"]["passed"], nominal=result["level1"]["nominal"])


def _indices(sites, rotation):
    position = {s: i for i, s in enumerate(sites)}
    return tuple(np.array([position[s] for s in rotation[k]]) for k in ("geometry_order", "held_site_ids"))


def _spectral_basis(lap, k):
    values, vectors = np.linalg.eigh(lap)
    return rep._fixed_basis(values, vectors, k)


def _retained(basis, gram):
    return float(np.clip(rep._energy(gram, np.asarray(basis)).sum(), 0, 1))


def _geometry(sites, coords, k):
    rule = e1.SPEC["spatial_graph"]
    if rule.get("null_type") != "component_degree_nonspatial":
        raise ValueError("Unrecognized E1 spatial graph null_type")
    adj = e1.build_8nn_geodesic_graph(sites, coords, k=rule["k"])
    distances = e1.haversine_km_matrix(coords)
    support_audit = e1.verify_graph_numerical_support(sites, coords, adj, k=rule["k"])
    if not support_audit["support_matches_intended_mask"]:
        return adj, distances, dict(status="unresolved_numerical_graph_underflow",
                                    support_audit=support_audit, trials=[], bases=[])
    trials, bases = [], []
    for seed in rule["seeds"]:
        trial = e1.component_degree_nonspatial_rewire(
            adj, distances, seed,
            min_changed_fraction=rule["min_changed_fraction"],
            max_attempts_factor=rule["max_attempts_factor"])
        rewired = trial.pop("adjacency")
        trials.append(dict(seed=seed, **trial))
        if rewired is not None:
            bases.append(_spectral_basis(rep._laplacian(rewired), k))
    mixed = len(bases) == len(trials)
    return adj, distances, dict(status="ok" if mixed else "unresolved_insufficient_mixing",
                                support_audit=support_audit, trials=trials, bases=bases if mixed else [])


def _representation(train, fit, layers, selection, k):
    start, end = selection["selection_stops"][:2]
    prefix = a._prefix(train, start)
    inner = rep.layers(prefix.z, train.W_phys)
    hold = a._later(prefix, train.y[start:end], train.mask[start:end])
    gram = hold.T @ hold
    weights = selection["weights"]
    inner_single = {name: _retained(_spectral_basis(lap, k), gram)
                    for name, lap in zip(LAYERS, inner)}
    inner_fusion = _retained(_spectral_basis(rep.combine(inner, weights), k), gram)
    full_gram = fit.z.T @ fit.z
    values, pca = np.linalg.eigh(full_gram)
    p = values[values > 0] / full_gram.trace()
    d_eff = float(np.exp(-p @ np.log(p)))
    eigen, modes = np.linalg.eigh(rep.combine(layers, weights))
    # The legacy QR comparator starts at the raw equal-layer 95% bandwidth.
    raw = fit.filled - fit.center
    equal_values, equal_basis = np.linalg.eigh(np.mean(layers, axis=0))
    width = rep._k95(rep._energy(raw.T @ raw, equal_basis), equal_values)
    record = dict(k=k, d_eff=d_eff, layer_weights=weights, inner_single=inner_single,
                  inner_fusion=inner_fusion, fusion=rep._fixed_basis(eigen, modes, k),
                  pca=rep._fixed_basis(values[::-1], pca[:, ::-1], k),
                  single={name: _spectral_basis(lap, k) for name, lap in zip(LAYERS, layers)})
    return record, modes[:, :k], equal_basis[:, :width]


def _field(y, graph, nonnegative):
    return SimpleNamespace(y=y, mask=np.isfinite(y), W_phys=graph, nonnegative=nonnegative)


def _trained_field(train, candidates, stops, k):
    selection = a.select_models(train, candidates, stops)
    fit = a._prefix(train, e1.TRAIN_TICKS)
    if not fit.support.all():
        raise ValueError("Training support changed after cohort selection")
    layers = rep.layers(fit.z, train.W_phys)
    lap = rep.combine(layers, selection["weights"])
    fit.cov = pl.fit_covariance(fit.z, lap, selection["decoder_covariance"])
    fit.decoder = fit.cov.std
    fit.placement = pl.fit_covariance(fit.z, lap, selection["placement_covariance"]).std
    info, basis, legacy = _representation(train, fit, layers, selection, k)
    return fit, selection, info, basis, legacy


def _decoder(fit):
    return {name: getattr(fit, name) for name in ("mu", "sd", "nonnegative", "decoder")}


def _slots(start, ticks):
    return np.array([((start+i*e1.CADENCE).month-1)*e1.PER_DAY + i % e1.PER_DAY for i in range(ticks)])


def _paired_training(x, graph, stops, candidates, k):
    joint = np.isfinite(x).all(axis=2)
    y = np.where(joint[:, :, None], x, np.nan)
    slots = _slots(e1.TRAIN_START, len(y))
    means = np.full((12*e1.PER_DAY, *x.shape[1:]), np.nan)
    for slot in range(len(means)):
        block = y[slots == slot]
        n = np.isfinite(block).sum(0)
        np.divide(np.nansum(block, axis=0), n, out=means[slot], where=n > 0)
    comparisons = {}
    for name, values in (("raw", y), ("anomalies", y-means[slots])):
        rows = {}
        for j, v in enumerate(VARIABLES):
            field = _field(values[:, :, j], graph, name == "raw" and e1.SPEC["variables"][v]["nonnegative"])
            # D1 is estimated on the simultaneous inputs for the physical comparisons.
            chosen = a.select_models(field, candidates, stops)
            f = a._prefix(field, len(values))
            lap = a._selected_laplacian(f.z, graph, chosen)
            f.decoder = pl.fit_covariance(f.z, lap, chosen["decoder_covariance"]).std
            eig = np.linalg.eigvalsh(f.z.T @ f.z)
            p = eig[eig > 0] / eig.sum()
            rows[v] = dict(_decoder(f), d_eff=float(np.exp(-p @ np.log(p))))
        comparisons[name] = rows
    return dict(fields=comparisons, means=np.where(np.isfinite(means), means, None))


def _freeze(design, training, catalog, adapter, rehearsal):
    sites = design["physical_sites"]
    _, locations = e1._station_index(catalog)
    coords = np.array([locations[s] for s in sites])
    k = ceil(len(sites)*e1.G1["dimension_fraction"])
    graph, distances, null = _geometry(sites, coords, k)
    x = _cube(design, training, e1.TRAIN_TICKS)
    stops, _ = pc.calendar_plan(len(x))
    rotations = design["rotations"]
    pools = [_indices(sites, r) for r in rotations]
    fits, fields, descriptors = {}, {}, {}
    for j, v in enumerate(VARIABLES):
        train = _field(x[:, :, j], graph, e1.SPEC["variables"][v]["nonnegative"])
        fit, selection, info, basis, legacy = _trained_field(train, pools[0][0], stops, k)
        fields[v] = dict(_decoder(fit), representation=info, selection=selection,
                         mask=_mask(train.mask), orders=[], g4=[])
        descriptors[v] = dict(site_ids=sites, train_ticks=len(x), train_end=e1.SPEC["train"][1],
                              placement=fit.placement, d_eff=info["d_eff"])
        del fit.z, fit.filled
        fits[v] = train, fit, basis, legacy
    override = adapter.source_freeze_sha256 if rehearsal else None
    level1 = e1.freeze_level1_predictions(adapter, design, descriptors, rehearsal_freeze_sha256=override)
    position = {s: i for i, s in enumerate(sites)}
    installed = {(p["variable"], p["rotation"], p["placement"]): [position[s] for s in p["installation_order"]]
                 for p in level1["predictions"]}
    g3 = [{} for _ in rotations]
    for v in VARIABLES:
        train, fit, basis, legacy = fits[v]
        for i, (pool, held) in enumerate(pools):
            order = {m: installed[v, i, m] for m in e1.L1["placements"]}
            cap = len(order["MI"])
            lw = pc.alpha_objective_sweep(fit.cov.lw, fit.sd, fit.support, pool, cap, alphas=(0., 1.))
            order.update(LW_only_P2_phys=lw[1.], LW_only_P2_std=lw[0.],
                         legacy_qr=pl._legacy_qr(legacy, pool)[:cap],
                         spatial_coverage=pl._coverage(distances, pool)[:cap],
                         random=[o[:cap] for o in e1.random_orders(pool)])
            fields[v]["orders"].append(order)
            scale = rotations[i]["training_scales"][v]
            fields[v]["g4"].append(_freeze_g4(train.y, fit, pool, coords, held,
                                               order["P2_phys"], scale, basis))
        policies, audit = _calibrate_g3(train, fields[v]["selection"], design, fit, fields[v]["orders"], v)
        fields[v]["calibration"] = audit
        for i, row in enumerate(policies):
            g3[i][v] = row
    paired = _paired_training(x, graph, stops, pools[0][0], k)
    calendar = e1.service_calendar()
    return dict(level1=level1, g3=g3, fields=fields, coordinates=coords, paired=paired, graph=null,
                decoder="D1", bootstrap=e1.SPEC["inference"], selection_stops=stops,
                evaluation_blocks=[[a.isoformat(), b.isoformat()] for a, b in
                                   [*calendar["evaluation"], calendar["partial"], calendar["shift"]]])


class InsufficientTargets(ValueError):
    """A registered service window has no observed held-site targets."""


def _d1_service(y, fit, held, scale):
    """Share the target mask and standardized inputs across the paired installations."""
    held = np.asarray(held, int)
    live = np.asfortranarray(np.isfinite(y))
    z = np.asfortranarray((y-fit.mu)/fit.sd)
    target = z[:, held]
    observed = live[:, held]
    variance = fit.sd[held]**2
    lower = -fit.mu[held]/fit.sd[held]

    def score(sites, window=slice(None)):
        sites = np.asarray(sites, int)
        valid = observed[window]
        counts = valid.sum(axis=0)
        supported = counts > 0
        if not supported.any():
            raise InsufficientTargets("No held-site observations in registered service window")
        pred = conditional_predict(fit.decoder, sites, z[window, sites], live[window, sites],
                                   targets=held)
        if fit.nonnegative:
            np.maximum(pred, lower, out=pred)
        err = np.where(valid, pred - target[window], 0.)
        sse = np.einsum("ij,ij->j", err, err)
        physical = np.sqrt((sse @ variance)/counts.sum()) / scale
        standardized = np.sqrt(np.mean(sse[supported]/counts[supported]))
        return float(physical), float(standardized)

    return score


def _outage_losses(score, layouts, scenarios):
    """Evaluate a common week and failed population, retaining each layout's own survivors."""
    losses = np.empty((len(scenarios), len(layouts)))
    for i, scenario in enumerate(scenarios):
        window = slice(scenario["start_day"]*e1.PER_DAY, scenario["end_day"]*e1.PER_DAY)
        failed = set(scenario["failed"])
        for j, layout in enumerate(layouts):
            survivors = [site for site in layout if site not in failed]
            losses[i, j] = score(survivors, window)[0]
    return losses


def _freeze_g4(train_y, fit, candidates, coords, held, p2, scale, basis):
    """Select redundancy on paired training weeks, then commit the evaluation footprints."""
    candidates = np.asarray(candidates, int)
    capacity = int(e1.G4["capacity"] * len(candidates))
    p2 = np.asarray(p2[:capacity], int)
    layouts = [p2 if rate == 0 else pl.a_optimal(
        fit.placement, candidates, p_fail=rate, max_budget=capacity, target_weights=fit.sd**2)
        for rate in e1.G4["redundancy_candidates"]]
    population = candidates.tolist()
    locations = np.asarray(coords)[candidates].tolist()
    retained = np.asarray(basis)[candidates].tolist()
    args = population, locations, retained
    trials = list(e1.outage_scenarios(*args, role="train"))
    risks = _outage_losses(_d1_service(train_y, fit, held, scale), layouts, trials).mean(axis=0)
    choice = int(np.argmin(risks))
    scenarios = list(e1.outage_scenarios(*args))
    return dict(candidates=population, coordinates=locations, training_basis=retained,
                n_supported=len(fit.sd), P2=p2.tolist(), P4=layouts[choice].tolist(),
                training_risks=risks.tolist(), redundancy=e1.G4["redundancy_candidates"][choice],
                scenarios=scenarios, scenarios_sha256=sc.canonical_sha256(scenarios))


def _score_g4(y, fit, held, frozen, scale):
    scenarios = frozen["scenarios"]
    if sc.canonical_sha256(scenarios) != frozen["scenarios_sha256"]:
        raise ValueError("G4 frozen evaluation scenarios differ from their commitment")
    layouts = frozen["P2"], frozen["P4"]
    score = _d1_service(y, fit, held, scale)
    normal = [score(layout)[0] for layout in layouts]
    # outage_scenarios emits seed, family, severity. G4 reduces family, severity, seed.
    shape = (e1.G4["seed_count"], len(e1.G4["families"]), len(e1.G4["severities"]), 2)
    losses = _outage_losses(score, layouts, scenarios).reshape(shape).transpose(1, 2, 0, 3)
    return dict(frozen, matched_targets_decoder_masks=True, normal_nrmse=normal,
                outage_nrmse=losses.tolist(),
                installed_losses=e1.installed_losses(frozen["candidates"], *layouts, scenarios).tolist())


def _score_g2(y, fit, held, orders, capacity, scale):
    """Decode each installation once for both services, including every random seed."""
    score = _d1_service(y, fit, held, scale)
    counts = sc.canonical_budget_grid(capacity, fractions=e1.G2["fractions"],
                                      abs_anchors=())["effective_budgets"]

    def curve(order):
        if len(order) < counts[-1]:
            raise ValueError("Incomplete G2 installation order")
        return np.asarray([score(order[:b]) for b in counts])

    curves = {name: curve(orders[name]) for name in (
        "P2_phys", "P2_std", "MI", "LW_only_P2_phys", "LW_only_P2_std", "legacy_qr",
        "spatial_coverage")}
    curves["random"] = np.asarray([curve(order) for order in orders["random"]])
    results = {}
    for j, (service, primary) in enumerate(zip(e1.L1["services"], ("P2_phys", "P2_std"))):
        results[service] = {
            name: curves["LW_only_" + primary if name == "LW_only_P2" else name][..., j].tolist()
            for name in (primary, *e1.G2["comparators"])}
    return results


def _load_decoder(field):
    return SimpleNamespace(mu=np.asarray(field["mu"]), sd=np.asarray(field["sd"]),
                           decoder=np.asarray(field["decoder"]), nonnegative=field["nonnegative"])


def _squared(y, fit, held, sites):
    live = np.isfinite(y[:, sites])
    z = (y[:, sites]-fit.mu[sites])/fit.sd[sites]
    pred = conditional_predict(fit.decoder, sites, z, live, targets=held)
    pred = pred*fit.sd[held] + fit.mu[held]
    if fit.nonnegative:
        np.maximum(pred, 0., out=pred)
    return np.square(pred-y[:, held])


def _gram(y, fit):
    z = (y-fit.mu)/fit.sd
    z = np.where(np.isfinite(z), z, 0.)
    gram = z.T @ z
    if not gram.trace() > 0:
        raise InsufficientTargets("No resolved evaluation energy")
    return gram


def _graph_scores(null, physical_basis, gram):
    bases = null["bases"]
    return dict(physical=_retained(physical_basis, gram),
                rewired=float(np.mean([_retained(b, gram) for b in bases])) if bases else None)


def _g1_rows(frozen, x):
    rows = {}
    for j, v in enumerate(VARIABLES):
        field = frozen["fields"][v]
        spec = field["representation"]
        gram = _gram(x[:, :, j], _load_decoder(field))
        single = {m: _retained(b, gram) for m, b in spec["single"].items()}
        rows[v] = dict(k=spec["k"], inner_single=spec["inner_single"], inner_fusion=spec["inner_fusion"],
                       layer_weights=spec["layer_weights"], future_single=single,
                       fusion=_retained(spec["fusion"], gram), pca=_retained(spec["pca"], gram),
                       **_graph_scores(frozen["graph"], spec["single"]["physical"], gram))
    return rows


def _directions(frozen, x, pools):
    paired = frozen["paired"]
    raw = np.where(np.isfinite(x).all(axis=2)[:, :, None], x, np.nan)
    seasonal = np.asarray(paired["means"], float)[_slots(e1.EVAL_START, len(raw))]
    results = {}
    for name, values in (("raw", raw), ("anomalies", raw-seasonal)):
        rows = {}
        try:
            for j, v in enumerate(VARIABLES):
                entry = paired["fields"][name][v]
                fit = _load_decoder(entry)
                y = values[:, :, j]
                rmses = []
                for pool, held in pools:
                    counts = np.isfinite(y[:, held]).sum(axis=0)
                    if not counts.sum():
                        raise InsufficientTargets("No paired held-site targets")
                    scale = np.sqrt(np.average(fit.sd[held]**2, weights=counts))
                    rmses.append(_d1_service(y, fit, held, scale)(pool[:len(pool)//5])[0])
                basis = frozen["fields"][v]["representation"]["single"]["physical"]
                rows[v] = dict(d_eff_std=entry["d_eff"], fixed_nrmse=float(np.mean(rmses)),
                               **_graph_scores(frozen["graph"], basis, _gram(y, fit)))
            results[name] = dict(e1.evaluate_directions(rows), variables=rows)
        except InsufficientTargets as exc:
            results[name] = _unresolved(exc)
    return results


def _g2_rows(rows):
    services = {}
    for service in e1.L1["services"]:
        curves = {m: np.stack([row[service][m] for row in rows], axis=1 if m == "random" else 0)
                  for m in rows[0][service]}
        services[service] = dict(curves, decoder="D1", fractions=e1.G2["fractions"],
                                 training_scales=[1.]*3, matched_targets=True)
    return services


def _unresolved(exc):
    return dict(passed=False, status="unresolved_insufficient_targets", reason=str(exc))


def _score(frozen, receipt, evaluation):
    design = frozen["design"]
    sites = design["physical_sites"]
    x = _cube(design, evaluation, e1.EVAL_TICKS)
    pools = [_indices(sites, r) for r in design["rotations"]]
    result = dict(directions=_directions(frozen, x, pools), graph_trials=frozen["graph"]["trials"],
                  graph_status=frozen["graph"]["status"], graph_support_audit=frozen["graph"]["support_audit"],
                  native_availability=np.isfinite(x).sum(axis=0), realized_mask=_mask(np.isfinite(x)))
    try:
        result["g1"] = e1.evaluate_g1_representation(_g1_rows(frozen, x), len(sites))
    except InsufficientTargets as exc:
        result["g1"] = _unresolved(exc)
    squared, g2, g3, g4 = {}, [], [], []
    for i, (pool, held) in enumerate(pools):
        curves, blocks, stress = [], {}, {}
        for j, v in enumerate(VARIABLES):
            field = frozen["fields"][v]
            y, fit, orders = x[:, :, j], _load_decoder(field), field["orders"][i]
            scale = design["rotations"][i]["training_scales"][v]
            budgets = [0, *sc.canonical_budget_grid(len(pool))["effective_budgets"]]
            for m in e1.L1["placements"]:
                order = np.asarray(orders[m], int)
                squared[v, m, i] = np.stack([_squared(y, fit, held, order[:b]) for b in budgets])
            try:
                curves.append(_score_g2(y, fit, held, orders, len(pool), scale))
            except InsufficientTargets as exc:
                result["g2"] = _unresolved(exc)
            try:
                blocks[v] = _g3_observations(design, y, fit, v, i, field["orders"], squared)
            except InsufficientTargets as exc:
                blocks[v] = _unresolved(exc)
            try:
                stress[v] = _score_g4(y, fit, held, field["g4"][i], scale)
            except InsufficientTargets as exc:
                result["g4"] = _unresolved(exc)
        if len(curves) == len(VARIABLES):
            g2.append(_g2_rows(curves))
        g4.append(stress)
        missing = [v for v in VARIABLES if "status" in blocks[v]]
        if missing:
            g3.append(dict(passed=False, status="unresolved_insufficient_targets",
                           rotation=i, fields=missing))
        else:
            item = e1.evaluate_g3_decision_sufficiency(
                frozen["g3"][i], blocks, rotation=i, expected_forecast_sha256=receipt["g3_sha256"][i])
            item["realized_blocks"] = {v: [dict(b, window=[str(d) for d in w])
                                             for w, b in series.items()] for v, series in blocks.items()}
            g3.append(item)
    result["g3"] = g3
    if "g2" not in result:
        result["g2"] = e1.evaluate_g2_placement_rotations(g2)
    if "g4" not in result:
        result["g4"] = e1.evaluate_g4_resilience_rotations(g4)
        result["g4"]["paired_trials"] = [{v: {k: row[k] for k in (
            "normal_nrmse", "outage_nrmse", "installed_losses", "scenarios_sha256")}
            for v, row in rotation.items()} for rotation in g4]
    expected = dict(expected_freeze_sha256=receipt["level1_sha256"],
                    rehearsal_freeze_sha256=receipt["stage3b_sha256"] if frozen["commitments"]["rehearsal"] else None)
    outcomes, uncertainty = e1.level1_outcomes_and_uncertainty(
        frozen["level1"], squared, design, frozen["coordinates"], **expected)
    result["uncertainty"] = uncertainty
    result["level1"] = e1.evaluate_level1_scaling_transfer(frozen["level1"], outcomes, **expected)
    result["curves"] = [dict(row, variable=v, service=s, placement=m, rotation=r)
                        for (v, s, m, r), row in outcomes.items()]
    return result
