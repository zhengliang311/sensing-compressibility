"""One external, single-use hydrology release shared by the freeze and eval jobs."""

from contextlib import suppress
from dataclasses import dataclass
from datetime import datetime, timezone
import errno
from hashlib import sha256
import os
from pathlib import Path
import platform
import socket
import stat
import subprocess

import networkx
import numpy
import scipy

from . import receipts
from .phase2d_adapter import STAGE3B_FREEZE_SHA256
from .phase2d_registry import _moment, _required, _sha
from .phase2d_tier2_hydrology_spec import (LAMAH, PANELS, REGISTRY_SHA256, loads_strict_json,
                                          verify_provider_snapshots)
from .scaling_protocol import _canonical_json, canonical_sha256


TIER2_RELEASE_ID = "phase2d_tier2_hydrology_v1"
ROOT = Path(__file__).resolve().parents[2]
ROLES = {"freeze", "eval"}
FREEZE_LINKS = ("freeze_attempt_id", "freeze_journal_sha256", "freeze_manifest_sha256",
                "freeze_receipt_sha256", "tier2_freeze_authorization_review_sha256")
EVAL_LINKS = FREEZE_LINKS + ("custodian_acquisition_receipt_sha256", "authorization_issued_at",
                             "first_custodian_eval_access_at")
_UNSUPPORTED_DIR_SYNC_ERRNOS = frozenset(
    e for e in (errno.EINVAL, errno.EBADF, errno.EROFS, errno.EOPNOTSUPP,
                getattr(errno, "ENOTSUP", errno.EOPNOTSUPP)) if e is not None
)


def _now():
    return datetime.now(timezone.utc).isoformat()


def environment():
    return (f"python={platform.python_version()},numpy={numpy.__version__},"
            f"scipy={scipy.__version__},networkx={networkx.__version__}")


def _expect(record, **fields):
    for key, value in fields.items():
        if not isinstance(record, dict) or key not in record or record[key] != value:
            raise ValueError(f"Tier 2 custody mismatch for {key}")
        if isinstance(value, bool) and record[key] is not value:
            raise ValueError(f"Boolean required for {key}")


def _cohort(row):
    flag, panels = row.get("allow_conditional_panels"), row.get("allowed_panels")
    expected = set(PANELS) if flag else set(PANELS) - {LAMAH}
    if (not isinstance(flag, bool) or not isinstance(panels, list)
            or len(panels) != len(expected) or set(panels) != expected):
        raise ValueError("Grant must cover all registered panels and specify conditional clearance")
    return expected


def all_frozen_parents_present(frozen, grant):
    expected = _cohort(grant)
    excluded = {} if LAMAH in expected else {LAMAH: "excluded_unresolved_exposure"}
    _expect(frozen, release_id=TIER2_RELEASE_ID, excluded=excluded)
    panels = frozen.get("panels")
    if not isinstance(panels, dict) or set(panels) != expected or not all(panels.values()):
        raise ValueError("Missing or unexpected panel in the single external freeze manifest")
    return True


def _check_eval_timeline(freeze, links, att, attempt_id, issued, access, expiry):
    """Apply the same chronology before reservation and on every journal replay."""
    _sha(links, "tier2_freeze_authorization_review_sha256")
    _sha(links, "custodian_acquisition_receipt_sha256")
    authorized = _moment(links, "authorization_issued_at")
    discovery = _moment(links, "first_custodian_eval_access_at")
    acquired = _moment(links, "acquisition_completed_at")
    snapshots = verify_provider_snapshots(links.get("snapshot_utc_by_provider"), freeze["allowed_panels"])
    if any(snapshot > acquired for snapshot in snapshots.values()):
        raise ValueError("Provider snapshot_utc is later than acquisition_completed_at")
    _expect(att, release_id=TIER2_RELEASE_ID, eval_attempt_id=attempt_id,
            forecasts_frozen=True, outcomes_sealed_at_freeze=True,
            **{k: links[k] for k in EVAL_LINKS})
    if not (_moment(freeze, "freeze_committed_at") <= authorized < discovery <= acquired
            <= issued <= _moment(att, "attested_at") < access <= expiry):
        raise ValueError("Invalid freeze, authorization, acquisition, grant or scorer chronology")


def _validate_ready(row, attempts, freeze):
    _required(row, "attempt_id", "role", "job_id", "host", "environment", "code_ref")
    _sha(row, "inputs_ref")
    role = row["role"]
    _expect(row, release_id=TIER2_RELEASE_ID, status="ready", can_read_outcomes=role == "eval")
    if role not in ROLES or any(a["attempt_id"] == row["attempt_id"] for a in attempts):
        raise ValueError("Invalid role or duplicate attempt")
    if {"score_start", "ended_at", "failure_reason", "affected_outcomes",
            "freeze_committed_at", "evaluation_sha256"} & row.keys():
        raise ValueError("A ready reservation cannot include scoring or terminal fields")
    start, expiry = _moment(row, "started_at"), _moment(row, "expires_at")
    if start > expiry:
        raise ValueError("Expired grant")
    panels = _cohort(row)
    previous = attempts[-1] if attempts else None
    if previous and previous["role"] == role:
        if (previous["status"] != "failed" or previous["failure_reason"] != "technical"
                or previous["exception_type"] != "OSError" or start < _moment(previous, "ended_at")):
            raise ValueError("Only logged byte-identical recovery after OSError is permitted")
        _expect(row, recovery_of=previous["attempt_id"], byte_identical_recovery=True,
                code_ref=previous["code_ref"], environment=previous["environment"],
                inputs_ref=previous["inputs_ref"], allowed_panels=previous["allowed_panels"])
    elif "recovery_of" in row or "byte_identical_recovery" in row:
        raise ValueError("Recovery requires a failed predecessor")
    if role == "freeze":
        if freeze or previous and previous["role"] != "freeze":
            raise ValueError("Cannot replace a committed freeze")
        return
    if not freeze or panels != _cohort(freeze):
        raise ValueError("Evaluation requires all frozen parents in one completed freeze")
    _expect(row, code_ref=freeze["code_ref"], environment=freeze["environment"],
            freeze_attempt_id=freeze["attempt_id"], freeze_journal_sha256=freeze["freeze_journal_sha256"],
            freeze_manifest_sha256=freeze["freeze_manifest_sha256"],
            freeze_receipt_sha256=freeze["freeze_receipt_sha256"])
    att = row.get("pre_score_attestation")
    access = _moment(row, "first_outcome_access_at")
    _check_eval_timeline(freeze, row, att, row["attempt_id"],
                         _moment(row.get("grant_evidence"), "issued_at"), access, expiry)
    if access < start:
        raise ValueError("Scorer access precedes reservation")
    if previous["role"] == role:
        _expect(row, **{k: previous[k] for k in (*EVAL_LINKS, "acquisition_completed_at", "snapshot_utc_by_provider")})
        if _moment(att, "attested_at") < _moment(previous, "ended_at"):
            raise ValueError("Recovery attestation precedes failed attempt")


def _transition(row, event, fields):
    """Only a separate committed score_start event can supply the scoring timestamp."""
    if row["status"] != "ready":
        raise ValueError("Terminal attempts are immutable")
    evaluation = row["role"] == "eval"
    first = _moment(row, "first_outcome_access_at" if evaluation else "started_at")
    expiry = _moment(row, "expires_at")
    if event == "score_start":
        if (not evaluation or "score_start" in row or set(fields) != {"score_start"}
                or not first <= _moment(fields, "score_start") <= expiry):
            raise ValueError("Scoring requires a ready, unexpired eval without a score_start")
        row.update(fields)
        return
    if event not in {"completed", "failed"} or fields.keys() & row.keys() or "score_start" in fields:
        raise ValueError("Invalid terminal transition")
    end = _moment(fields, "ended_at")
    if end < (_moment(row, "score_start") if "score_start" in row else first):
        raise ValueError("Attempt ended before access or scoring")
    if event == "failed":
        reason = fields.get("failure_reason")
        outcomes = fields.get("affected_outcomes")
        if (reason not in {"technical", "nontechnical"}
                or reason == "technical" and fields.get("exception_type") != "OSError"
                or not isinstance(outcomes, list) or not outcomes):
            raise ValueError("Preserve failure reason and affected outcomes")
    elif end > expiry:
        raise ValueError("Grant expired before completion")
    elif evaluation:
        if "score_start" not in row:
            raise ValueError("Durable score_start required before eval completion")
        _sha(fields, "evaluation_sha256")
    else:
        _expect(fields, all_frozen_parents_present=True)
        _sha(fields, "freeze_manifest_sha256")
        _sha(fields, "freeze_receipt_sha256")
        if not end <= _moment(fields, "freeze_committed_at") <= expiry:
            raise ValueError("Freeze commitment outside grant window")
    row.update(fields, status=event)


def _sync_directory(path):
    """Propagate durability errors on filesystems supporting directory fsync."""
    if os.name == "posix":
        try:
            fd = os.open(path, os.O_RDONLY)
            try:
                os.fsync(fd)
            finally:
                os.close(fd)
        except OSError as exc:
            if exc.errno not in _UNSUPPORTED_DIR_SYNC_ERRNOS:
                raise


class Tier2ReleaseJournal:
    """Validate the complete chain on load and serialize each append at the expected head."""

    def __init__(self, journal_path, release_id=TIER2_RELEASE_ID):
        if release_id != TIER2_RELEASE_ID:
            raise ValueError("Unknown release namespace")
        self.path = Path(journal_path)

    def _load(self):
        if not self.path.exists():
            return []
        doc = loads_strict_json(self.path.read_bytes())
        _expect(doc, release_id=TIER2_RELEASE_ID)
        events = doc.get("transitions")
        if not events or doc.get("journal_sha256") != events[-1].get("journal_sha256"):
            raise ValueError("Invalid release journal head")
        return events

    @staticmethod
    def _snapshot(events):
        attempts, head, freeze = [], None, None
        for event in events:
            _expect(event, release_id=TIER2_RELEASE_ID, prior_journal_sha256=head)
            head = canonical_sha256({k: v for k, v in event.items() if k != "journal_sha256"})
            if head != event.get("journal_sha256"):
                raise ValueError("Broken release journal chain")
            kind, fields = event["event"], event["fields"]
            if kind == "ready":
                row = dict(fields, attempt_id=event["attempt_id"], status="ready")
                _validate_ready(row, attempts, freeze)
                attempts.append(row)
            else:
                if not attempts or event["attempt_id"] != attempts[-1]["attempt_id"]:
                    raise ValueError("Transition requires the current reserved attempt")
                row = attempts[-1]
                _transition(row, kind, fields)
                if kind == "completed" and row["role"] == "freeze":
                    freeze = dict(row, freeze_journal_sha256=head)
        return dict(release_id=TIER2_RELEASE_ID, attempts=attempts, journal_sha256=head, freeze=freeze)

    def snapshot(self):
        return self._snapshot(self._load())

    def reserve_attempt(self, attempt, *, prior_journal_sha256):
        _required(attempt, "attempt_id")
        if attempt.get("status", "ready") != "ready":
            raise ValueError("Reserve ready attempts only")
        fields = {k: v for k, v in attempt.items() if k not in {"attempt_id", "status"}}
        return self._commit(attempt["attempt_id"], "ready", fields, prior_journal_sha256)

    def record_scoring_start(self, attempt_id, *, score_start, prior_journal_sha256):
        return self._commit(attempt_id, "score_start", dict(score_start=score_start), prior_journal_sha256)

    def finalize_attempt(self, attempt_id, *, status, prior_journal_sha256, **fields):
        if status not in {"completed", "failed"}:
            raise ValueError("Terminal status required")
        return self._commit(attempt_id, status, fields, prior_journal_sha256)

    def _commit(self, attempt_id, kind, fields, prior):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        lock = self.path.with_name(self.path.name + ".lock")
        pending = self.path.with_name(self.path.name + ".tmp")
        synced = False
        try:
            fd = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        except FileExistsError as exc:
            raise ValueError("Concurrent release journal reservation") from exc
        try:
            os.close(fd)
            events = self._load()
            if prior != (events[-1]["journal_sha256"] if events else None):
                raise ValueError("Stale prior_journal_sha256")
            event = dict(release_id=TIER2_RELEASE_ID, prior_journal_sha256=prior,
                         event=kind, fields=fields, attempt_id=attempt_id, committed_at=_now())
            event["journal_sha256"] = canonical_sha256(event)
            events.append(event)
            result = self._snapshot(events)
            doc = dict(release_id=TIER2_RELEASE_ID, transitions=events, journal_sha256=result["journal_sha256"])
            with pending.open("wb") as stream:
                stream.write(_canonical_json(doc))
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(pending, self.path)
            _sync_directory(self.path.parent)
            synced = True
            return result
        finally:
            with suppress(OSError):
                pending.unlink(missing_ok=True)
            if synced:
                lock.unlink(missing_ok=True)
            else:
                with suppress(OSError):
                    lock.unlink(missing_ok=True)


def clear_stale_journal_lock(journal_path):
    """Remove only the lock of a verified terminal journal, without a new reservation."""
    journal = Tier2ReleaseJournal(journal_path)
    attempts = journal.snapshot()["attempts"]
    if not attempts or attempts[-1]["status"] not in {"completed", "failed"}:
        raise ValueError("Stale lock cleanup requires a terminal journal")
    journal.path.with_name(journal.path.name + ".lock").unlink(missing_ok=True)


def write_json(path, payload, *, readonly=True):
    path = Path(path)
    data = _canonical_json(payload)
    with path.open("xb") as stream:
        stream.write(data)
        stream.flush()
        os.fsync(stream.fileno())
    if readonly:
        path.chmod(0o444)
    return receipts.digest(path)


def publish_committed_evaluation(out_dir, journal_path):
    """Resume publication of the completed attempt without reopening any observations."""
    attempts = Tier2ReleaseJournal(journal_path).snapshot()["attempts"]
    if not attempts or attempts[-1]["role"] != "eval" or attempts[-1]["status"] != "completed":
        raise ValueError("A completed evaluation is required for publication")
    pending = Path(out_dir) / "evaluation.json.tmp"
    final = pending.with_name("evaluation.json")
    if pending.exists() and final.exists():
        raise ValueError("Ambiguous evaluation publication: both result files exist")
    result = final if final.exists() else pending
    receipts.verify(result, attempts[-1]["evaluation_sha256"])
    if stat.S_IMODE(result.stat().st_mode) != 0o444:
        result.chmod(0o444)
    _sync_directory(Path(journal_path).parent)
    if result == pending:
        os.replace(pending, final)
    _sync_directory(final.parent)
    return final


def _nonroot():
    if os.name != "posix" or os.geteuid() == 0:
        raise ValueError("Strict isolation requires a non-root POSIX process")


def _readonly(path, directory=False):
    mode = 0o555 if directory else 0o444
    if (path.is_symlink() or not (path.is_dir() if directory else path.is_file())
            or stat.S_IMODE(path.stat().st_mode) != mode or os.access(path, os.W_OK)):
        raise ValueError(f"Expected non-writable mode {oct(mode)} for {path}")


def verify_stage_isolation(stage_dir, expected_files, *, inputs_manifest, require_strict_posix_isolation=True):
    """Called only after reservation. Reject any extra stage files or directories."""
    root = Path(stage_dir)
    files = {Path(p) for p in expected_files}
    directories = {d for f in files for d in f.parents if d != Path(".")}
    if require_strict_posix_isolation:
        _nonroot()
        _readonly(Path(inputs_manifest))
        _readonly(root, directory=True)
    found = set()
    for item in root.rglob("*"):
        name = item.relative_to(root)
        if (item.is_symlink() or name not in files | directories
                or not (item.is_dir() if name in directories else item.is_file())):
            raise ValueError(f"Unexpected stage object {name}")
        if require_strict_posix_isolation:
            _readonly(item, directory=name in directories)
        found.add(name)
    if not files or found != files | directories:
        raise ValueError("Missing authorized stage files")
    return dict(release_id=TIER2_RELEASE_ID, verified_at=_now(), host=socket.gethostname(),
                euid=os.geteuid() if hasattr(os, "geteuid") else None, process_id=os.getpid(),
                strict_posix_isolation=require_strict_posix_isolation, stage_dir=str(root),
                authorized_files=sorted(p.as_posix() for p in files))


def _read_external(path, expected_sha256=None):
    path = Path(path)
    _readonly(path)
    raw = path.read_bytes()
    if expected_sha256 is not None and sha256(raw).hexdigest() != expected_sha256:
        raise ValueError(f"External archive bytes changed for {path.name}")
    return loads_strict_json(raw)


def _read_acquisition(path, grant, freeze, frozen, inputs_ref):
    """Check custodian evidence against the freeze before opening any staged outcomes."""
    digest = grant["custodian_acquisition_receipt_sha256"]
    receipt = _read_external(path, digest)
    if canonical_sha256(receipt) != digest:
        raise ValueError("Noncanonical custodian acquisition receipt bytes")
    _expect(receipt, receipt_version="phase2d_tier2_custodian_acquisition_v1",
            release_id=TIER2_RELEASE_ID, synthetic=False,
            freeze_committed_at=freeze["freeze_committed_at"], staged_inputs_manifest_sha256=inputs_ref,
            broad_inventory_discovery_performed=False, replacement_stations_added=0,
            allowed_panels=grant["allowed_panels"], allow_conditional_panels=grant["allow_conditional_panels"],
            authorization_issued_at=grant["authorization_issued_at"],
            first_custodian_eval_access_at=grant["first_custodian_eval_access_at"],
            **{key: grant[key] for key in FREEZE_LINKS})
    panels = receipt.get("panels")
    if not isinstance(panels, dict) or panels.keys() != frozen["panels"].keys():
        raise ValueError("Acquisition must cover the exact frozen panel set")
    snapshots = receipt.get("snapshot_utc_by_provider")
    verify_provider_snapshots(snapshots, panels)
    for pid, acquired in panels.items():
        _expect(acquired, roster_sha256=canonical_sha256(frozen["panels"][pid]["station_ids"]),
                dates=PANELS[pid]["eval"], transfer_failure_count=0)
        if "snapshot_utc" in acquired:
            _expect(acquired, snapshot_utc=snapshots[PANELS[pid]["provider"]])
        _sha(acquired, "observations_sha256")
        fraction = acquired.get("genuine_absence_fraction")
        if type(fraction) not in (int, float) or not 0 <= fraction <= 0.20:
            raise ValueError(f"Invalid genuine_absence_fraction for {pid}")
    return receipt


@dataclass(frozen=True)
class Tier2Dispatch:
    role: str
    job_id: str
    attempt_id: str
    code_ref: str
    environment: str
    journal_path: Path
    prior_journal_sha256: str | None
    inputs_manifest: Path
    inputs_ref: str
    out_dir: Path
    custodian_authority_json: Path | None = None
    stage_grant_json: Path | None = None
    expected_stage_grant_sha256: str | None = None
    recovery_of: str | None = None

    def verify(self, role, *, stage_dir, freeze_manifest=None, attestation_json=None,
               acquisition_receipt_json=None):
        """No discovery of the stage, including the input manifest, before journal reservation."""
        from scripts.v2 import verify_phase2d_tier2_hydrology as pins

        receipt = pins.check_spec()
        _expect(receipt, access="sealed", spec_sha256=pins.TIER2_SPEC_SHA256,
                document_sha256=pins.TIER2_DOCUMENT_SHA256)
        if role not in ROLES or role != self.role or not self.job_id or not self.attempt_id:
            raise ValueError("Unregistered Tier 2 dispatch")
        if not all((self.custodian_authority_json, self.stage_grant_json, self.expected_stage_grant_sha256)):
            raise ValueError("Tier 2 access sealed without independent authority and grant")
        # Lexical comparisons avoid even a stat on the proposed outcome mount.
        stage, output = (Path(os.path.abspath(p)) for p in (stage_dir, self.out_dir))
        paths = [self.custodian_authority_json, self.stage_grant_json, self.inputs_manifest, self.journal_path]
        if role == "eval":
            if not freeze_manifest or not attestation_json or not acquisition_receipt_json:
                raise ValueError("External freeze, acquisition receipt and pre-score attestation required")
            paths.extend([freeze_manifest, attestation_json, acquisition_receipt_json])
        elif freeze_manifest or attestation_json or acquisition_receipt_json:
            raise ValueError("Eval metadata is outside the freeze role")
        if (stage.is_relative_to(ROOT) or output.is_relative_to(ROOT)
                or output.is_relative_to(stage) or stage.is_relative_to(output)):
            raise ValueError("Separate external stage and output directories required")
        for name in paths:
            path = Path(os.path.abspath(name))
            if any(path.is_relative_to(p) for p in (ROOT, stage, output)):
                raise ValueError("Custody metadata must be outside the stage, repository and output")
        head = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, encoding="utf-8").strip()
        if self.code_ref != head or self.environment != environment():
            raise ValueError("Unapproved code ref or environment")
        commitments = dict(code_ref=head, environment=self.environment, registry_sha256=REGISTRY_SHA256,
                           spec_sha256=pins.TIER2_SPEC_SHA256, document_sha256=pins.TIER2_DOCUMENT_SHA256,
                           stage3b_freeze_sha256=STAGE3B_FREEZE_SHA256)
        _nonroot()
        grant, evidence = self._verify_stage_grant(commitments)
        changes = subprocess.check_output(
            ["git", "status", "--porcelain", "--", "sensingcompress/v2", "scripts/v2"], cwd=ROOT)
        if changes:
            raise ValueError("Uncommitted v2 code cannot run in a production release")
        return commitments, grant, evidence

    def _verify_stage_grant(self, commitments):
        _readonly(self.custodian_authority_json)
        authority_bytes = self.custodian_authority_json.read_bytes()
        authority = loads_strict_json(authority_bytes)
        _expect(authority, release_id=TIER2_RELEASE_ID,
                authority_version="phase2d_tier2_custodian_authority_v1")
        anchors = authority.get("authorized_grants")
        if not isinstance(anchors, dict) or set(anchors) != ROLES:
            raise ValueError("Unknown or missing custodian grant roles")
        for role, value in anchors.items():
            if value is not None:
                _sha(anchors, role)
        digest = anchors[self.role]
        if not digest or digest != self.expected_stage_grant_sha256:
            raise ValueError("Stage grant lacks independent custodian authorization")
        grant = _read_external(self.stage_grant_json, digest)
        if canonical_sha256(grant) != digest:
            raise ValueError("Noncanonical stage grant bytes")
        _expect(grant, release_id=TIER2_RELEASE_ID, grant_version="phase2d_tier2_stage_grant_v1",
                status="authorized", allowed_role=self.role, authorized_host=socket.gethostname(),
                authorized_job_id=self.job_id, expected_prior_journal_sha256=self.prior_journal_sha256,
                authorized_inputs_ref=self.inputs_ref, offline=True, requeues_disabled=True, **commitments)
        if authority.get("synthetic") or grant.get("synthetic"):
            raise ValueError("Synthetic grants cannot authorize production access")
        _sha(grant, "authorized_inputs_ref")
        _cohort(grant)
        if not _moment(grant, "issued_at") <= datetime.now(timezone.utc) <= _moment(grant, "expires_at"):
            raise ValueError("Stage grant outside its validity window")
        if self.role == "eval":
            _required(grant, "freeze_attempt_id")
            for key in FREEZE_LINKS[1:]:
                _sha(grant, key)
            _sha(grant, "custodian_acquisition_receipt_sha256")
            _moment(grant, "authorization_issued_at")
            _moment(grant, "first_custodian_eval_access_at")
        if self.recovery_of:
            _expect(grant, recovery_of=self.recovery_of, byte_identical_recovery=True)
        elif "recovery_of" in grant or "byte_identical_recovery" in grant:
            raise ValueError("Recovery grant requires an explicit predecessor")
        evidence = dict(custodian_authority_sha256=sha256(authority_bytes).hexdigest(),
                        stage_grant_sha256=digest, issued_at=grant["issued_at"], expires_at=grant["expires_at"])
        return grant, evidence

    def reserve(self, journal, *, grant, evidence, **links):
        now = _now()
        row = dict(release_id=TIER2_RELEASE_ID, role=self.role, job_id=self.job_id,
                   attempt_id=self.attempt_id, host=socket.gethostname(), process_id=os.getpid(),
                   code_ref=self.code_ref, environment=self.environment, inputs_ref=self.inputs_ref,
                   started_at=now, expires_at=grant["expires_at"], grant_evidence=evidence,
                   can_read_outcomes=self.role == "eval", allowed_panels=grant["allowed_panels"],
                   allow_conditional_panels=grant["allow_conditional_panels"], **links)
        if self.role == "eval":
            row["first_outcome_access_at"] = now
        if self.recovery_of:
            row.update(recovery_of=self.recovery_of, byte_identical_recovery=True)
        return journal.reserve_attempt(row, prior_journal_sha256=self.prior_journal_sha256)

    def score_start(self, journal):
        started = _now()
        journal.record_scoring_start(self.attempt_id, score_start=started,
                                     prior_journal_sha256=journal.snapshot()["journal_sha256"])
        return started

    def finish(self, journal, **fields):
        ended = _now()
        if self.role == "freeze":
            fields["freeze_committed_at"] = ended
        return journal.finalize_attempt(self.attempt_id, status="completed", ended_at=ended,
                                        prior_journal_sha256=journal.snapshot()["journal_sha256"], **fields)

    def failed(self, journal, exc):
        technical = isinstance(exc, OSError)
        return journal.finalize_attempt(
            self.attempt_id, status="failed", ended_at=_now(),
            prior_journal_sha256=journal.snapshot()["journal_sha256"],
            exception_type="OSError" if technical else type(exc).__name__,
            failure_reason="technical" if technical else "nontechnical",
            affected_outcomes=[f"{self.role}: {type(exc).__name__}: {exc}"])

    def commit_freeze(self, journal, frozen, isolation_sha256):
        row = journal.snapshot()["attempts"][-1]
        _expect(row, role="freeze", status="ready", attempt_id=self.attempt_id)
        all_frozen_parents_present(frozen, row)
        _expect(frozen["commitments"], code_ref=self.code_ref, environment=self.environment,
                registry_sha256=REGISTRY_SHA256, stage3b_freeze_sha256=STAGE3B_FREEZE_SHA256)
        digest = write_json(self.out_dir / "freeze_manifest.json", frozen)
        receipt = dict(release_id=TIER2_RELEASE_ID, freeze_attempt_id=self.attempt_id,
                       freeze_manifest_sha256=digest, physical_isolation_receipt_sha256=isolation_sha256,
                       inputs_ref=self.inputs_ref, all_frozen_parents_present=True)
        receipt_sha = write_json(self.out_dir / "freeze_receipt.json", receipt)
        completed = self.finish(journal, freeze_manifest_sha256=digest, freeze_receipt_sha256=receipt_sha,
                                all_frozen_parents_present=True)
        return dict(receipt, status="completed", freeze_receipt_sha256=receipt_sha,
                    freeze_journal_sha256=completed["journal_sha256"],
                    freeze_committed_at=completed["freeze"]["freeze_committed_at"])

    def verify_frozen(self, journal, commitments, grant, *, freeze_manifest, attestation_json,
                      acquisition_receipt_json):
        state = journal.snapshot()
        freeze = state["freeze"]
        if not freeze or state["journal_sha256"] != self.prior_journal_sha256:
            raise ValueError("Missing completed external freeze or stale prior journal")
        _expect(grant, freeze_attempt_id=freeze["attempt_id"], **{k: freeze[k] for k in FREEZE_LINKS[1:4]})
        path = Path(freeze_manifest)
        receipt = _read_external(path.with_name("freeze_receipt.json"), freeze["freeze_receipt_sha256"])
        _expect(receipt, release_id=TIER2_RELEASE_ID, freeze_attempt_id=freeze["attempt_id"],
                freeze_manifest_sha256=freeze["freeze_manifest_sha256"], inputs_ref=freeze["inputs_ref"],
                all_frozen_parents_present=True)
        _sha(receipt, "physical_isolation_receipt_sha256")
        _read_external(path.with_name("physical_isolation_receipt.json"),
                       receipt["physical_isolation_receipt_sha256"])
        frozen = _read_external(path, freeze["freeze_manifest_sha256"])
        _expect(frozen, commitments=commitments)
        all_frozen_parents_present(frozen, grant)
        acquired = _read_acquisition(acquisition_receipt_json, grant, freeze, frozen, self.inputs_ref)
        att = _read_external(attestation_json)
        links = {k: grant[k] for k in EVAL_LINKS}
        links["acquisition_completed_at"] = acquired.get("acquisition_completed_at")
        links["snapshot_utc_by_provider"] = acquired["snapshot_utc_by_provider"]
        _check_eval_timeline(freeze, links, att, self.attempt_id, _moment(grant, "issued_at"),
                             datetime.now(timezone.utc), _moment(grant, "expires_at"))
        return frozen, dict(links, pre_score_attestation=att), acquired
