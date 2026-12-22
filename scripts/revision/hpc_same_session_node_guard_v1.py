"""Fail-closed same-SSH-session node guard contract (non-executing v1).

This module specifies and validates a two-phase protocol for a future HPC launcher.  It
does not open a network connection, inspect a host, spawn a process, or execute science.
Production is deliberately disabled until the real node/IP/interface registry, group
public key, guard-source identity, and a reviewed same-process ``execve`` driver are
independently pinned outside the candidate attestation.

Trust model
-----------
The protocol assumes a trusted cluster OS and sshd plus one fixed ECDSA P-256 group key
shared by node001--node007.  A group signature authenticates membership in that trusted
software domain; it does *not* establish independent physical-node identity.  A cluster
administrator, root compromise, hypervisor, firmware, or BMC remains stronger than this
guard.  Fixed hostname/IP/interface pins and process/session observations only provide
fail-closed continuity within one already authenticated, persistent SSH connection.

The future driver must obtain :class:`TrustedAuthority` from an independent stable-read
verifier.  Expected identities are intentionally absent from attestation artifacts, so a
candidate cannot self-pin by repackaging its own bytes.  Before science, the driver must
obtain an identity grant and a fresh pre-exec authorization, then replace the attested
guard process with the exact bound argv/environment via same-process ``execve``.  The
science runtime must implement periodic signed revalidation.  Before a grant, any failure
means ``NO_SCIENCE``.  After a grant, every disconnect, timeout, or ambiguity means
``UNKNOWN_ACTIVE`` and forbids automatic retry.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from enum import StrEnum
from functools import wraps as _wraps
from hashlib import sha256 as _sha256
from ipaddress import IPv4Address as _IPv4Address
from json import dumps as _json_dumps
from json import loads as _json_loads
from re import compile as _re_compile
from secrets import token_bytes as _token_bytes
from threading import Lock as _Lock
from threading import RLock as _RLock
from typing import Any, Final, NoReturn

SCHEMA: Final = "hpc_same_session_node_guard_v1"
ATTESTATION_SCHEMA: Final = f"{SCHEMA}/attestation"
CHALLENGE_SCHEMA: Final = f"{SCHEMA}/challenge"
CAPABILITY_SCHEMA: Final = f"{SCHEMA}/capability"
AUTHORIZATION_SCHEMA: Final = f"{SCHEMA}/pre_exec_authorization"
AUTHORITY_PROVENANCE_SCHEMA: Final = f"{SCHEMA}/authority_receipt_provenance"
RUNTIME_HANDOFF_SCHEMA: Final = f"{SCHEMA}/runtime_handoff"
PERIODIC_RECEIPT_SCHEMA: Final = f"{SCHEMA}/periodic_receipt"

PRODUCTION_EXECUTION_ENABLED: Final = False
NETWORK_ACCESS_ENABLED: Final = False
SCIENCE_LAUNCH_ENABLED: Final = False
FORMAL_AUTHORITY_LOADING_ENABLED: Final = False
PRODUCTION_DISABLED_REASON: Final = (
    "real deployment pins and reviewed stable-read/same-process-exec driver are absent"
)

REQUIRED_NODE_NAMES: Final = tuple(f"node{index:03d}" for index in range(1, 8))
ECDSA_VERIFIER_ABI: Final = "ECDSA-P256/SHA-256/IEEE-P1363-64/LOW-S; canonical-json-ascii-sorted-v1"
MAX_CHALLENGES: Final = 1_024
MAX_MAPPING_ITEMS: Final = 64
MAX_JSON_CONTAINER_ITEMS: Final = 512
MAX_JSON_NODES: Final = 8_192
MAX_JSON_DEPTH: Final = 16
MAX_ATTESTATION_JSON_BYTES: Final = 262_144
MAX_ARGV_ITEMS: Final = 256
MAX_ARGV_ITEM_BYTES: Final = 4_096
MAX_ARGV_TOTAL_BYTES: Final = 131_072
MAX_ENVIRONMENT_ITEMS: Final = 128
MAX_ENVIRONMENT_VALUE_BYTES: Final = 4_096
MAX_ENVIRONMENT_TOTAL_BYTES: Final = 131_072
MAX_AUTHORIZATION_VALIDITY_NS: Final = 60_000_000_000
NEXT_OPERATION: Final = "same-attested-pid-execve-without-fork"


def _canonical_bytes(value: Any, _dumps: Any = _json_dumps) -> bytes:
    return _dumps(
        value,
        allow_nan=False,
        ensure_ascii=True,
        separators=(",", ":"),
        sort_keys=True,
    ).encode("ascii")


ECDSA_VERIFIER_ABI_SHA256: Final = _sha256(ECDSA_VERIFIER_ABI.encode("ascii")).hexdigest()

_SHA256_RE = _re_compile(r"[0-9a-f]{64}\Z")
_NONCE_RE = _re_compile(r"[0-9a-f]{64}\Z")
_HOST_RE = _re_compile(r"node00[1-7]\Z")
_IFACE_RE = _re_compile(r"[A-Za-z0-9_.:-]{1,32}\Z")
_NS_RE = _re_compile(r"(?:net|mnt):\[[1-9][0-9]{0,19}\]\Z")
_BOOT_ID_RE = _re_compile(
    r"[0-9a-f]{8}-[0-9a-f]{4}-[1-5][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}\Z"
)
_ENV_KEY_RE = _re_compile(r"[A-Z_][A-Z0-9_]{0,63}\Z")
_FORBIDDEN_ENV_PARTS: Final = (
    "PASSWORD",
    "PASSWD",
    "SECRET",
    "TOKEN",
    "CREDENTIAL",
    "PRIVATE_KEY",
)
_FORBIDDEN_ENV_KEYS: Final = frozenset(
    {
        "BASH_ENV",
        "ENV",
        "LD_AUDIT",
        "LD_LIBRARY_PATH",
        "LD_PRELOAD",
        "PYTHONINSPECT",
        "PYTHONPATH",
        "PYTHONSTARTUP",
    }
)
_FORBIDDEN_EXECUTABLES: Final = frozenset(
    {"bash", "dash", "kill", "pkill", "renice", "scp", "sftp", "sh", "ssh", "sudo"}
)
_MAX_CHALLENGE_WINDOW_NS: Final = 60_000_000_000
_MAX_INT64: Final = (1 << 63) - 1
_ENTROPY_BYTES: Final = 32
_MAX_ENTROPY_ATTEMPTS: Final = 8
_CONNECTION_SESSION_SEQUENCE = 0
_CONNECTION_SESSION_SEQUENCE_LOCK = _Lock()

# NIST P-256 / secp256r1 domain parameters.
_P: Final = 0xFFFFFFFF00000001000000000000000000000000FFFFFFFFFFFFFFFFFFFFFFFF
_A: Final = _P - 3
_B: Final = 0x5AC635D8AA3A93E7B3EBBD55769886BC651D06B0CC53B0F63BCE3C3E27D2604B
_N: Final = 0xFFFFFFFF00000000FFFFFFFFFFFFFFFFBCE6FAADA7179E84F3B9CAC2FC632551
_GX: Final = 0x6B17D1F2E12C4247F8BCE6E563A440F277037D812DEB33A0F4A13945D898C296
_GY: Final = 0x4FE342E2FE1A7F9B8EE7EB4A7C0F9E162BCE33576B315ECECBB6406837BF51F5


class Disposition(StrEnum):
    """Externally meaningful fail-closed state."""

    NO_SCIENCE = "NO_SCIENCE"
    CAPABILITY_GRANTED = "CAPABILITY_GRANTED"
    UNKNOWN_ACTIVE = "UNKNOWN_ACTIVE"


class ChallengePurpose(StrEnum):
    IDENTITY = "identity"
    PRE_EXEC = "pre_exec"
    PERIODIC = "periodic"


class AuthorityAuthentication(StrEnum):
    """Authentication strength of an authority object in this non-production module."""

    CALLER_ASSERTED = "caller_asserted"
    EXTERNALLY_VERIFIED = "externally_verified"


class GuardRejectedError(RuntimeError):
    """Protocol rejection carrying the only safe recovery disposition."""

    def __init__(self, reason: str, disposition: Disposition, retry_permitted: bool) -> None:
        super().__init__(reason)
        self.reason = reason
        self.disposition = disposition
        self.retry_permitted = retry_permitted


class ProductionDisabledError(RuntimeError):
    """Raised by every deliberately unavailable execution or network surface."""


# Concise protocol-facing aliases; implementation class names retain the project lint suffix.
GuardRejected = GuardRejectedError
ProductionDisabled = ProductionDisabledError


def _is_int(value: object) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _require_int(name: str, value: object, *, minimum: int, maximum: int) -> int:
    if not _is_int(value) or not minimum <= value <= maximum:
        raise ValueError(f"{name} is outside its required integer range")
    return value


def _require_sha256(name: str, value: object) -> str:
    if not isinstance(value, str) or _SHA256_RE.fullmatch(value) is None:
        raise ValueError(f"{name} must be a lowercase SHA-256 digest")
    return value


def _require_exact_keys(mapping: Mapping[str, Any], required: frozenset[str], name: str) -> None:
    if not isinstance(mapping, Mapping):
        raise ValueError(f"{name} must be a mapping")
    try:
        count = len(mapping)
    except BaseException as exc:
        raise ValueError(f"{name} has no trustworthy bounded length") from exc
    if count > MAX_MAPPING_ITEMS:
        raise ValueError(f"{name} exceeds the mapping member limit")
    keys: list[object] = []
    try:
        for key in mapping:
            if len(keys) >= MAX_MAPPING_ITEMS:
                raise ValueError(f"{name} exceeds the mapping member limit")
            keys.append(key)
    except BaseException as exc:
        if isinstance(exc, ValueError):
            raise
        raise ValueError(f"{name} keys could not be read safely") from exc
    if len(keys) != count:
        raise ValueError(f"{name} changed while its keys were read")
    actual = frozenset(keys)
    if actual != required:
        missing = sorted(required - actual, key=repr)
        extra = sorted(actual - required, key=repr)
        raise ValueError(f"{name} keys differ: missing={missing}, extra={extra}")


def _identity(value: Any) -> str:
    return _sha256(_canonical_bytes(value)).hexdigest()


def _serialized_transition(method: Callable[..., Any]) -> Callable[..., Any]:
    """Serialize one state transition and preserve UNKNOWN_ACTIVE on BaseException."""

    @_wraps(method)
    def wrapped(self: SameSessionNodeGuard, *args: Any, **kwargs: Any) -> Any:
        try:
            with self._state_lock:
                return method(self, *args, **kwargs)
        except GuardRejected:
            raise
        except BaseException:
            with self._state_lock:
                if self._capability is not None:
                    self._outstanding = None
                    self._disposition = Disposition.UNKNOWN_ACTIVE
            raise

    return wrapped


def _bounded_utf8(name: str, value: object, *, maximum: int, allow_empty: bool = False) -> bytes:
    if not isinstance(value, str) or (not allow_empty and not value):
        requirement = "a string" if allow_empty else "a non-empty string"
        raise ValueError(f"{name} must be {requirement}")
    try:
        encoded = value.encode("utf-8", errors="strict")
    except UnicodeEncodeError as exc:
        raise ValueError(f"{name} is not valid UTF-8 text") from exc
    if len(encoded) > maximum:
        raise ValueError(f"{name} exceeds its UTF-8 byte limit")
    return encoded


def _validate_json_shape(value: Any) -> None:
    """Bound an already byte-bounded JSON tree before canonical reserialization."""

    remaining = MAX_JSON_NODES
    stack: list[tuple[Any, int]] = [(value, 0)]
    while stack:
        current, depth = stack.pop()
        remaining -= 1
        if remaining < 0:
            raise ValueError("attestation JSON exceeds the node limit")
        if depth > MAX_JSON_DEPTH:
            raise ValueError("attestation JSON exceeds the nesting limit")
        if isinstance(current, Mapping):
            if len(current) > MAX_MAPPING_ITEMS:
                raise ValueError("attestation JSON mapping exceeds the member limit")
            stack.extend((item, depth + 1) for item in current.values())
        elif isinstance(current, list):
            if len(current) > MAX_JSON_CONTAINER_ITEMS:
                raise ValueError("attestation JSON array exceeds the item limit")
            stack.extend((item, depth + 1) for item in current)


def _point_add(
    left: tuple[int, int] | None, right: tuple[int, int] | None
) -> tuple[int, int] | None:
    if left is None:
        return right
    if right is None:
        return left
    x1, y1 = left
    x2, y2 = right
    if x1 == x2 and (y1 + y2) % _P == 0:
        return None
    if left == right:
        if y1 == 0:
            return None
        slope = ((3 * x1 * x1 + _A) * pow(2 * y1, -1, _P)) % _P
    else:
        slope = ((y2 - y1) * pow((x2 - x1) % _P, -1, _P)) % _P
    x3 = (slope * slope - x1 - x2) % _P
    y3 = (slope * (x1 - x3) - y1) % _P
    return x3, y3


def _scalar_mult(scalar: int, point: tuple[int, int]) -> tuple[int, int] | None:
    result: tuple[int, int] | None = None
    addend: tuple[int, int] | None = point
    value = scalar
    while value:
        if value & 1:
            result = _point_add(result, addend)
        addend = _point_add(addend, addend)
        value >>= 1
    return result


@dataclass(frozen=True)
class GroupPublicKey:
    """Pinned P-256 public point; private group material is never accepted here."""

    x: int
    y: int

    def __post_init__(self) -> None:
        _require_int("group_public_key.x", self.x, minimum=1, maximum=_P - 1)
        _require_int("group_public_key.y", self.y, minimum=1, maximum=_P - 1)
        if (self.y * self.y - (self.x * self.x * self.x + _A * self.x + _B)) % _P:
            raise ValueError("group public key is not on P-256")
        if _scalar_mult(_N, (self.x, self.y)) is not None:
            raise ValueError("group public key has the wrong order")

    def to_mapping(self) -> dict[str, str]:
        return {"x": f"{self.x:064x}", "y": f"{self.y:064x}"}

    @property
    def identity_sha256(self) -> str:
        return _identity(self.to_mapping())


def _verify_ecdsa_p256(
    public_key: GroupPublicKey,
    message: bytes,
    signature_hex: str,
    _digest: Any = _sha256,
) -> bool:
    if not isinstance(signature_hex, str) or len(signature_hex) != 128:
        return False
    try:
        signature = bytes.fromhex(signature_hex)
    except ValueError:
        return False
    if signature.hex() != signature_hex:
        return False
    r = int.from_bytes(signature[:32], "big")
    s = int.from_bytes(signature[32:], "big")
    if not (1 <= r < _N and 1 <= s <= _N // 2):
        return False
    z = int.from_bytes(_digest(message).digest(), "big")
    inverse = pow(s, -1, _N)
    first = _scalar_mult((z * inverse) % _N, (_GX, _GY))
    second = _scalar_mult((r * inverse) % _N, (public_key.x, public_key.y))
    candidate = _point_add(first, second)
    return candidate is not None and candidate[0] % _N == r


# This source is fixed inside the reviewed module and freshly loaded into an isolated
# namespace for every verification.  It deliberately does not resolve the ambient
# module helpers above at verification time.  Its identity is part of caller-asserted
# pins here and must be independently fixed by the unavailable production receipt
# verifier before deployment.
_FIXED_ECDSA_VERIFIER_SOURCE_BYTES: Final = b"""def verify(public_key, message, signature_hex):
    def point_add(left, right):
        if left is None:
            return right
        if right is None:
            return left
        x1, y1 = left
        x2, y2 = right
        if x1 == x2 and (y1 + y2) % P == 0:
            return None
        if left == right:
            if y1 == 0:
                return None
            slope = ((3 * x1 * x1 + A) * pow(2 * y1, -1, P)) % P
        else:
            slope = ((y2 - y1) * pow((x2 - x1) % P, -1, P)) % P
        x3 = (slope * slope - x1 - x2) % P
        y3 = (slope * (x1 - x3) - y1) % P
        return x3, y3

    def scalar_mult(scalar, point):
        result = None
        addend = point
        value = scalar
        while value:
            if value & 1:
                result = point_add(result, addend)
            addend = point_add(addend, addend)
            value >>= 1
        return result

    try:
        public_point = (public_key.x, public_key.y)
    except BaseException:
        return False
    if not (
        isinstance(public_point[0], int)
        and not isinstance(public_point[0], bool)
        and isinstance(public_point[1], int)
        and not isinstance(public_point[1], bool)
        and 1 <= public_point[0] < P
        and 1 <= public_point[1] < P
    ):
        return False
    if (
        public_point[1] * public_point[1]
        - (public_point[0] * public_point[0] * public_point[0] + A * public_point[0] + B)
    ) % P:
        return False
    if scalar_mult(N, public_point) is not None:
        return False
    if not isinstance(message, bytes):
        return False
    if not isinstance(signature_hex, str) or len(signature_hex) != 128:
        return False
    try:
        signature = bytes.fromhex(signature_hex)
    except ValueError:
        return False
    if signature.hex() != signature_hex:
        return False
    r = int.from_bytes(signature[:32], "big")
    s = int.from_bytes(signature[32:], "big")
    if not (1 <= r < N and 1 <= s <= N // 2):
        return False
    z = int.from_bytes(digest(message).digest(), "big")
    inverse = pow(s, -1, N)
    first = scalar_mult((z * inverse) % N, (GX, GY))
    second = scalar_mult((r * inverse) % N, public_point)
    candidate = point_add(first, second)
    return candidate is not None and candidate[0] % N == r
"""
ECDSA_VERIFIER_IMPLEMENTATION_SHA256: Final = _sha256(
    _FIXED_ECDSA_VERIFIER_SOURCE_BYTES
).hexdigest()


def _load_fixed_ecdsa_verifier(
    source: bytes = _FIXED_ECDSA_VERIFIER_SOURCE_BYTES,
    _curve_a: int = _A,
    _curve_b: int = _B,
    _curve_gx: int = _GX,
    _curve_gy: int = _GY,
    _curve_n: int = _N,
    _curve_p: int = _P,
    _compile_source: Callable[..., Any] = compile,
    _execute_source: Callable[..., Any] = exec,
    _digest: Callable[..., Any] = _sha256,
    _base_exception_type: type[BaseException] = BaseException,
    _bool_type: type[bool] = bool,
    _bytes_type: type[bytes] = bytes,
    _callable: Callable[[object], bool] = callable,
    _int_type: type[int] = int,
    _isinstance: Callable[[object, object], bool] = isinstance,
    _len: Callable[[object], int] = len,
    _pow: Callable[..., int] = pow,
    _runtime_error_type: type[RuntimeError] = RuntimeError,
    _str_type: type[str] = str,
    _value_error_type: type[ValueError] = ValueError,
) -> Callable[[GroupPublicKey, bytes, str], bool]:
    namespace: dict[str, Any] = {
        "A": _curve_a,
        "B": _curve_b,
        "GX": _curve_gx,
        "GY": _curve_gy,
        "N": _curve_n,
        "P": _curve_p,
        "__builtins__": {
            "BaseException": _base_exception_type,
            "ValueError": _value_error_type,
            "bool": _bool_type,
            "bytes": _bytes_type,
            "int": _int_type,
            "isinstance": _isinstance,
            "len": _len,
            "pow": _pow,
            "str": _str_type,
        },
        "digest": _digest,
    }
    compiled = _compile_source(source, "<fixed-hpc-guard-ecdsa-verifier>", "exec")
    _execute_source(compiled, namespace)  # noqa: S102 - reviewed immutable private source only
    verifier = namespace.get("verify")
    if not _callable(verifier):
        raise _runtime_error_type("fixed ECDSA verifier failed to load")
    return verifier


def _verify_with_fixed_ecdsa_source(
    public_key: GroupPublicKey,
    message: bytes,
    signature_hex: str,
    _source: bytes = _FIXED_ECDSA_VERIFIER_SOURCE_BYTES,
    _loader: Callable[[], Callable[[GroupPublicKey, bytes, str], bool]] = (
        _load_fixed_ecdsa_verifier
    ),
) -> bool:
    # A fresh private namespace prevents mutation of a previously returned function's
    # globals from persisting into a later verification.
    verifier = _loader(_source)
    return verifier(public_key, message, signature_hex)


_FIXED_ECDSA_VERIFIER: Final = _verify_with_fixed_ecdsa_source


@dataclass(frozen=True)
class NodeEndpoint:
    hostname: str
    ipv4: str
    interface: str

    def __post_init__(self) -> None:
        if not isinstance(self.hostname, str) or _HOST_RE.fullmatch(self.hostname) is None:
            raise ValueError("hostname must be one of node001--node007")
        if type(self.ipv4) is not str:
            raise ValueError("node IPv4 address must be canonical text")
        try:
            address = _IPv4Address(self.ipv4)
        except Exception as exc:
            raise ValueError("node IPv4 address is invalid") from exc
        if (
            address.is_loopback
            or address.is_link_local
            or address.is_multicast
            or address.is_unspecified
        ):
            raise ValueError("node IPv4 address is not eligible")
        if str(address) != self.ipv4:
            raise ValueError("node IPv4 address is not canonical text")
        if not isinstance(self.interface, str) or _IFACE_RE.fullmatch(self.interface) is None:
            raise ValueError("interface name is invalid")

    def to_mapping(self) -> dict[str, str]:
        return {
            "hostname": self.hostname,
            "interface": self.interface,
            "ipv4": self.ipv4,
        }


@dataclass(frozen=True)
class ResourceLimits:
    max_rss_bytes: int
    cpu_time_seconds: int
    wall_time_seconds: int
    max_file_bytes: int
    max_open_files: int
    max_processes: int
    heartbeat_seconds: int

    def __post_init__(self) -> None:
        _require_int("max_rss_bytes", self.max_rss_bytes, minimum=1, maximum=1 << 50)
        _require_int("cpu_time_seconds", self.cpu_time_seconds, minimum=1, maximum=31_536_000)
        _require_int("wall_time_seconds", self.wall_time_seconds, minimum=1, maximum=31_536_000)
        _require_int("max_file_bytes", self.max_file_bytes, minimum=1, maximum=1 << 60)
        _require_int("max_open_files", self.max_open_files, minimum=3, maximum=1_048_576)
        _require_int("max_processes", self.max_processes, minimum=1, maximum=1_048_576)
        _require_int("heartbeat_seconds", self.heartbeat_seconds, minimum=1, maximum=86_400)
        if self.heartbeat_seconds > self.wall_time_seconds:
            raise ValueError("heartbeat interval exceeds wall-time limit")

    def to_mapping(self) -> dict[str, int]:
        return {
            "cpu_time_seconds": self.cpu_time_seconds,
            "heartbeat_seconds": self.heartbeat_seconds,
            "max_file_bytes": self.max_file_bytes,
            "max_open_files": self.max_open_files,
            "max_processes": self.max_processes,
            "max_rss_bytes": self.max_rss_bytes,
            "wall_time_seconds": self.wall_time_seconds,
        }

    @classmethod
    def from_mapping(cls, mapping: Mapping[str, Any]) -> ResourceLimits:
        keys = frozenset(
            {
                "cpu_time_seconds",
                "heartbeat_seconds",
                "max_file_bytes",
                "max_open_files",
                "max_processes",
                "max_rss_bytes",
                "wall_time_seconds",
            }
        )
        _require_exact_keys(mapping, keys, "resource_limits")
        return cls(**{key: mapping[key] for key in keys})


@dataclass(frozen=True)
class ExecutionTarget:
    """Exact argv, environment, affinity, and limits authorized by external pins."""

    argv: tuple[str, ...]
    environment: tuple[tuple[str, str], ...]
    cpu_affinity: tuple[int, ...]
    limits: ResourceLimits

    def __post_init__(self) -> None:
        if type(self.limits) is not ResourceLimits:
            raise ValueError("limits must be a ResourceLimits object")
        if not isinstance(self.argv, tuple) or not 1 <= len(self.argv) <= MAX_ARGV_ITEMS:
            raise ValueError("argv must be a non-empty bounded tuple")
        argv_bytes = 0
        lowered_tokens: list[str] = []
        for index, token in enumerate(self.argv):
            encoded = _bounded_utf8(f"argv[{index}]", token, maximum=MAX_ARGV_ITEM_BYTES)
            if b"\x00" in encoded or b"\n" in encoded or b"\r" in encoded:
                raise ValueError("argv contains an invalid token")
            argv_bytes += len(encoded) + 1
            if argv_bytes > MAX_ARGV_TOTAL_BYTES:
                raise ValueError("argv exceeds the total UTF-8 byte limit")
            lowered_tokens.append(token.lower())
        executable = self.argv[0].replace("\\", "/").rstrip("/").rsplit("/", 1)[-1].lower()
        if executable in _FORBIDDEN_EXECUTABLES:
            raise ValueError("control-plane executable is forbidden")
        forbidden_fragments = (
            "--force",
            "stricthostkeychecking=no",
            "userknownhostsfile=/dev/null",
            "known_hosts",
        )
        if any(fragment in token for token in lowered_tokens for fragment in forbidden_fragments):
            raise ValueError("argv requests a forbidden override")

        if not isinstance(self.environment, tuple) or len(self.environment) > MAX_ENVIRONMENT_ITEMS:
            raise ValueError("environment must be a bounded tuple")
        keys: list[str] = []
        environment_bytes = 0
        for item in self.environment:
            if not isinstance(item, tuple) or len(item) != 2:
                raise ValueError("environment entries must be key/value tuples")
            key, value = item
            if not isinstance(key, str) or _ENV_KEY_RE.fullmatch(key) is None:
                raise ValueError("environment key is invalid")
            if key in _FORBIDDEN_ENV_KEYS or any(part in key for part in _FORBIDDEN_ENV_PARTS):
                raise ValueError("secret-bearing or loader environment key is forbidden")
            encoded_value = _bounded_utf8(
                f"environment[{key}]",
                value,
                maximum=MAX_ENVIRONMENT_VALUE_BYTES,
                allow_empty=True,
            )
            if b"\x00" in encoded_value:
                raise ValueError("environment value is invalid")
            environment_bytes += len(key.encode("ascii")) + len(encoded_value) + 2
            if environment_bytes > MAX_ENVIRONMENT_TOTAL_BYTES:
                raise ValueError("environment exceeds the total UTF-8 byte limit")
            keys.append(key)
        if keys != sorted(keys) or len(keys) != len(set(keys)):
            raise ValueError("environment keys must be sorted and unique")

        if (
            not isinstance(self.cpu_affinity, tuple)
            or not self.cpu_affinity
            or len(self.cpu_affinity) > MAX_JSON_CONTAINER_ITEMS
        ):
            raise ValueError("CPU affinity must be a non-empty tuple")
        for cpu in self.cpu_affinity:
            _require_int("cpu_affinity", cpu, minimum=0, maximum=1_048_575)
        if tuple(sorted(set(self.cpu_affinity))) != self.cpu_affinity:
            raise ValueError("CPU affinity must be sorted and unique")

    def to_mapping(self) -> dict[str, Any]:
        return {
            "argv": list(self.argv),
            "cpu_affinity": list(self.cpu_affinity),
            "environment": [[key, value] for key, value in self.environment],
            "resource_limits": self.limits.to_mapping(),
        }

    @property
    def identity_sha256(self) -> str:
        return _identity(self.to_mapping())

    @classmethod
    def from_mapping(cls, mapping: Mapping[str, Any]) -> ExecutionTarget:
        keys = frozenset({"argv", "cpu_affinity", "environment", "resource_limits"})
        _require_exact_keys(mapping, keys, "execution_target")
        argv_value = mapping["argv"]
        affinity_value = mapping["cpu_affinity"]
        environment_value = mapping["environment"]
        if type(argv_value) is not list:
            raise ValueError("argv must be a JSON array")
        if len(argv_value) > MAX_ARGV_ITEMS:
            raise ValueError("argv exceeds the item limit")
        if type(affinity_value) is not list:
            raise ValueError("cpu_affinity must be a JSON array")
        if len(affinity_value) > MAX_JSON_CONTAINER_ITEMS:
            raise ValueError("cpu_affinity exceeds the item limit")
        if type(environment_value) is not list:
            raise ValueError("environment must be a JSON array")
        if len(environment_value) > MAX_ENVIRONMENT_ITEMS:
            raise ValueError("environment exceeds the item limit")
        environment: list[tuple[str, str]] = []
        for item in environment_value:
            if type(item) is not list or len(item) != 2:
                raise ValueError("environment entry must be a two-item JSON array")
            environment.append((item[0], item[1]))
        limits_value = mapping["resource_limits"]
        if not isinstance(limits_value, Mapping):
            raise ValueError("resource_limits must be a mapping")
        return cls(
            argv=tuple(argv_value),
            environment=tuple(environment),
            cpu_affinity=tuple(affinity_value),
            limits=ResourceLimits.from_mapping(limits_value),
        )


@dataclass(frozen=True)
class AuthorityReceiptProvenance:
    """Caller-supplied provenance claims; never sufficient for formal authentication."""

    receipt_manifest_file_sha256: str
    receipt_manifest_identity_sha256: str
    receipt_verifier_source_sha256: str
    receipt_verifier_implementation_sha256: str

    def __post_init__(self) -> None:
        for name, value in (
            ("receipt_manifest_file_sha256", self.receipt_manifest_file_sha256),
            ("receipt_manifest_identity_sha256", self.receipt_manifest_identity_sha256),
            ("receipt_verifier_source_sha256", self.receipt_verifier_source_sha256),
            (
                "receipt_verifier_implementation_sha256",
                self.receipt_verifier_implementation_sha256,
            ),
        ):
            _require_sha256(name, value)

    def to_mapping(self) -> dict[str, str]:
        return {
            "receipt_manifest_file_sha256": self.receipt_manifest_file_sha256,
            "receipt_manifest_identity_sha256": self.receipt_manifest_identity_sha256,
            "receipt_verifier_implementation_sha256": (self.receipt_verifier_implementation_sha256),
            "receipt_verifier_source_sha256": self.receipt_verifier_source_sha256,
            "schema": AUTHORITY_PROVENANCE_SCHEMA,
        }

    @property
    def identity_sha256(self) -> str:
        return _identity(self.to_mapping())


@dataclass(frozen=True)
class AuthorityPins:
    """Bound configuration claims; formal provenance is intentionally unavailable here."""

    authority_epoch: str
    node_registry: tuple[NodeEndpoint, ...]
    group_public_key: GroupPublicKey
    runtime_sha256: str
    plan_sha256: str
    science_source_sha256: str
    guard_source_sha256: str
    verifier_abi_sha256: str
    verifier_implementation_sha256: str
    expected_uid: int
    expected_gid: int
    authorization_validity_ns: int
    execution_target: ExecutionTarget

    def __post_init__(self) -> None:
        epoch = _bounded_utf8("authority_epoch", self.authority_epoch, maximum=128)
        if any(byte < 0x20 or byte == 0x7F for byte in epoch):
            raise ValueError("authority_epoch is invalid")
        if not isinstance(self.node_registry, tuple):
            raise ValueError("node_registry must be a tuple")
        if any(type(endpoint) is not NodeEndpoint for endpoint in self.node_registry):
            raise ValueError("node_registry entries must be NodeEndpoint objects")
        if type(self.group_public_key) is not GroupPublicKey:
            raise ValueError("group_public_key must be a GroupPublicKey object")
        if type(self.execution_target) is not ExecutionTarget:
            raise ValueError("execution_target must be an ExecutionTarget object")
        names = tuple(endpoint.hostname for endpoint in self.node_registry)
        if names != REQUIRED_NODE_NAMES:
            raise ValueError("registry must contain node001--node007 in canonical order")
        addresses = tuple(endpoint.ipv4 for endpoint in self.node_registry)
        if len(set(addresses)) != len(addresses):
            raise ValueError("node IPv4 addresses must be unique")
        _require_sha256("runtime_sha256", self.runtime_sha256)
        _require_sha256("plan_sha256", self.plan_sha256)
        _require_sha256("science_source_sha256", self.science_source_sha256)
        _require_sha256("guard_source_sha256", self.guard_source_sha256)
        _require_sha256("verifier_abi_sha256", self.verifier_abi_sha256)
        _require_sha256("verifier_implementation_sha256", self.verifier_implementation_sha256)
        if self.verifier_abi_sha256 != ECDSA_VERIFIER_ABI_SHA256:
            raise ValueError("ECDSA verifier ABI is not the compiled contract ABI")
        if self.verifier_implementation_sha256 != ECDSA_VERIFIER_IMPLEMENTATION_SHA256:
            raise ValueError(
                "ECDSA verifier implementation is not the fixed contract implementation"
            )
        _require_int("expected_uid", self.expected_uid, minimum=0, maximum=(1 << 31) - 1)
        _require_int("expected_gid", self.expected_gid, minimum=0, maximum=(1 << 31) - 1)
        _require_int(
            "authorization_validity_ns",
            self.authorization_validity_ns,
            minimum=1,
            maximum=MAX_AUTHORIZATION_VALIDITY_NS,
        )
        if self.authorization_validity_ns > self.execution_target.limits.heartbeat_seconds * 10**9:
            raise ValueError("authorization validity exceeds one controller heartbeat interval")

    def endpoint(self, hostname: str) -> NodeEndpoint:
        for endpoint in self.node_registry:
            if endpoint.hostname == hostname:
                return endpoint
        raise ValueError("requested hostname is not pinned")

    def to_mapping(self) -> dict[str, Any]:
        return {
            "authority_epoch": self.authority_epoch,
            "authorization_validity_ns": self.authorization_validity_ns,
            "execution_target": self.execution_target.to_mapping(),
            "expected_gid": self.expected_gid,
            "expected_uid": self.expected_uid,
            "group_public_key": self.group_public_key.to_mapping(),
            "guard_source_sha256": self.guard_source_sha256,
            "node_registry": [endpoint.to_mapping() for endpoint in self.node_registry],
            "plan_sha256": self.plan_sha256,
            "runtime_sha256": self.runtime_sha256,
            "science_source_sha256": self.science_source_sha256,
            "verifier_abi_sha256": self.verifier_abi_sha256,
            "verifier_implementation_sha256": self.verifier_implementation_sha256,
        }

    @property
    def identity_sha256(self) -> str:
        return _identity(self.to_mapping())


@dataclass(frozen=True)
class TrustedAuthority:
    """Unauthenticated authority candidate for local contract validation only.

    Matching a caller-supplied object to caller-supplied hashes is useful consistency
    checking, not provenance.  Consequently this public class is always marked
    ``caller_asserted`` and cannot enable execution or a formal submission decision.
    """

    pins: AuthorityPins
    caller_asserted_authority_sha256: str
    caller_asserted_guard_source_sha256: str
    caller_asserted_verifier_implementation_sha256: str
    receipt_provenance: AuthorityReceiptProvenance

    def __post_init__(self) -> None:
        if type(self.pins) is not AuthorityPins:
            raise ValueError("pins must be an AuthorityPins object")
        if type(self.receipt_provenance) is not AuthorityReceiptProvenance:
            raise ValueError("receipt_provenance must be a canonical provenance object")
        authority = _require_sha256(
            "caller_asserted_authority_sha256",
            self.caller_asserted_authority_sha256,
        )
        guard = _require_sha256(
            "caller_asserted_guard_source_sha256",
            self.caller_asserted_guard_source_sha256,
        )
        verifier = _require_sha256(
            "caller_asserted_verifier_implementation_sha256",
            self.caller_asserted_verifier_implementation_sha256,
        )
        if authority != self.pins.identity_sha256:
            raise ValueError("authority pins do not match the caller assertion")
        if guard != self.pins.guard_source_sha256:
            raise ValueError("guard source does not match the caller assertion")
        if verifier != ECDSA_VERIFIER_IMPLEMENTATION_SHA256:
            raise ValueError("verifier implementation does not match the fixed implementation")

    @property
    def authentication(self) -> AuthorityAuthentication:
        return AuthorityAuthentication.CALLER_ASSERTED

    @property
    def authenticated(self) -> bool:
        return False

    @property
    def submission_eligible(self) -> bool:
        return False


def load_formally_authenticated_authority(*_args: object, **_kwargs: object) -> NoReturn:
    """Remain unavailable until external stable-read receipt verification is deployed."""

    raise ProductionDisabled(PRODUCTION_DISABLED_REASON)


_OBSERVATION_KEYS: Final = frozenset(
    {
        "boot_id",
        "cpu_affinity",
        "dmi_available",
        "dmi_sha256",
        "gid",
        "guard_pid",
        "guard_parent_pid",
        "guard_source_sha256",
        "guard_start_ticks",
        "hostname",
        "interface",
        "ipv4",
        "machine_id_sha256",
        "remote_observed_monotonic_ns",
        "mount_namespace",
        "net_namespace",
        "plan_sha256",
        "resource_limits",
        "runtime_sha256",
        "science_source_sha256",
        "shell_pid",
        "shell_parent_pid",
        "shell_start_ticks",
        "ssh_channel_binding_sha256",
        "sshd_pid",
        "sshd_start_ticks",
        "uid",
        "verifier_abi_sha256",
        "verifier_implementation_sha256",
    }
)


@dataclass(frozen=True)
class SessionObservation:
    hostname: str
    ipv4: str
    interface: str
    boot_id: str
    machine_id_sha256: str
    dmi_available: bool
    dmi_sha256: str | None
    net_namespace: str
    mount_namespace: str
    uid: int
    gid: int
    sshd_pid: int
    sshd_start_ticks: int
    shell_pid: int
    shell_parent_pid: int
    shell_start_ticks: int
    guard_pid: int
    guard_parent_pid: int
    guard_start_ticks: int
    ssh_channel_binding_sha256: str
    runtime_sha256: str
    plan_sha256: str
    science_source_sha256: str
    guard_source_sha256: str
    verifier_abi_sha256: str
    verifier_implementation_sha256: str
    cpu_affinity: tuple[int, ...]
    resource_limits: ResourceLimits
    remote_observed_monotonic_ns: int

    def __post_init__(self) -> None:
        if type(self.resource_limits) is not ResourceLimits:
            raise ValueError("observation limits must be a ResourceLimits object")
        NodeEndpoint(self.hostname, self.ipv4, self.interface)
        if not isinstance(self.boot_id, str) or _BOOT_ID_RE.fullmatch(self.boot_id) is None:
            raise ValueError("boot_id must be a canonical UUID")
        _require_sha256("machine_id_sha256", self.machine_id_sha256)
        if not isinstance(self.dmi_available, bool):
            raise ValueError("dmi_available must be boolean")
        if self.dmi_available:
            _require_sha256("dmi_sha256", self.dmi_sha256)
        elif self.dmi_sha256 is not None:
            raise ValueError("dmi_sha256 must be null when DMI is unavailable")
        if not isinstance(self.net_namespace, str) or _NS_RE.fullmatch(self.net_namespace) is None:
            raise ValueError("net namespace identity is invalid")
        if (
            not isinstance(self.mount_namespace, str)
            or _NS_RE.fullmatch(self.mount_namespace) is None
            or not self.mount_namespace.startswith("mnt:")
        ):
            raise ValueError("mount namespace identity is invalid")
        if not self.net_namespace.startswith("net:"):
            raise ValueError("network namespace identity is invalid")
        _require_int("uid", self.uid, minimum=0, maximum=(1 << 31) - 1)
        _require_int("gid", self.gid, minimum=0, maximum=(1 << 31) - 1)
        for name, value in (
            ("sshd_pid", self.sshd_pid),
            ("shell_pid", self.shell_pid),
            ("shell_parent_pid", self.shell_parent_pid),
            ("guard_pid", self.guard_pid),
            ("guard_parent_pid", self.guard_parent_pid),
        ):
            _require_int(name, value, minimum=1, maximum=(1 << 31) - 1)
        if len({self.sshd_pid, self.shell_pid, self.guard_pid}) != 3:
            raise ValueError("sshd, shell, and guard PIDs must be distinct")
        if self.shell_parent_pid != self.sshd_pid or self.guard_parent_pid != self.shell_pid:
            raise ValueError("process topology must be sshd -> shell -> guard")
        for name, value in (
            ("sshd_start_ticks", self.sshd_start_ticks),
            ("shell_start_ticks", self.shell_start_ticks),
            ("guard_start_ticks", self.guard_start_ticks),
        ):
            _require_int(name, value, minimum=1, maximum=_MAX_INT64)
        if not (self.sshd_start_ticks <= self.shell_start_ticks <= self.guard_start_ticks):
            raise ValueError("process start ticks contradict sshd -> shell -> guard topology")
        for name, value in (
            ("ssh_channel_binding_sha256", self.ssh_channel_binding_sha256),
            ("runtime_sha256", self.runtime_sha256),
            ("plan_sha256", self.plan_sha256),
            ("science_source_sha256", self.science_source_sha256),
            ("guard_source_sha256", self.guard_source_sha256),
            ("verifier_abi_sha256", self.verifier_abi_sha256),
            ("verifier_implementation_sha256", self.verifier_implementation_sha256),
        ):
            _require_sha256(name, value)
        if (
            not isinstance(self.cpu_affinity, tuple)
            or not self.cpu_affinity
            or len(self.cpu_affinity) > MAX_JSON_CONTAINER_ITEMS
        ):
            raise ValueError("observation CPU affinity is empty")
        for cpu in self.cpu_affinity:
            _require_int("cpu_affinity", cpu, minimum=0, maximum=1_048_575)
        if tuple(sorted(set(self.cpu_affinity))) != self.cpu_affinity:
            raise ValueError("observation CPU affinity is not canonical")
        _require_int(
            "remote_observed_monotonic_ns",
            self.remote_observed_monotonic_ns,
            minimum=0,
            maximum=_MAX_INT64,
        )

    def to_mapping(self) -> dict[str, Any]:
        return {
            "boot_id": self.boot_id,
            "cpu_affinity": list(self.cpu_affinity),
            "dmi_available": self.dmi_available,
            "dmi_sha256": self.dmi_sha256,
            "gid": self.gid,
            "guard_pid": self.guard_pid,
            "guard_parent_pid": self.guard_parent_pid,
            "guard_source_sha256": self.guard_source_sha256,
            "guard_start_ticks": self.guard_start_ticks,
            "hostname": self.hostname,
            "interface": self.interface,
            "ipv4": self.ipv4,
            "machine_id_sha256": self.machine_id_sha256,
            "remote_observed_monotonic_ns": self.remote_observed_monotonic_ns,
            "mount_namespace": self.mount_namespace,
            "net_namespace": self.net_namespace,
            "plan_sha256": self.plan_sha256,
            "resource_limits": self.resource_limits.to_mapping(),
            "runtime_sha256": self.runtime_sha256,
            "science_source_sha256": self.science_source_sha256,
            "shell_pid": self.shell_pid,
            "shell_parent_pid": self.shell_parent_pid,
            "shell_start_ticks": self.shell_start_ticks,
            "ssh_channel_binding_sha256": self.ssh_channel_binding_sha256,
            "sshd_pid": self.sshd_pid,
            "sshd_start_ticks": self.sshd_start_ticks,
            "uid": self.uid,
            "verifier_abi_sha256": self.verifier_abi_sha256,
            "verifier_implementation_sha256": self.verifier_implementation_sha256,
        }

    def stable_mapping(self) -> dict[str, Any]:
        result = self.to_mapping()
        del result["remote_observed_monotonic_ns"]
        return result

    @property
    def stable_identity_sha256(self) -> str:
        return _identity(self.stable_mapping())

    @classmethod
    def from_mapping(cls, mapping: Mapping[str, Any]) -> SessionObservation:
        _require_exact_keys(mapping, _OBSERVATION_KEYS, "session_observation")
        affinity = mapping["cpu_affinity"]
        limits = mapping["resource_limits"]
        if type(affinity) is not list:
            raise ValueError("observation CPU affinity must be a JSON array")
        if len(affinity) > MAX_JSON_CONTAINER_ITEMS:
            raise ValueError("observation CPU affinity exceeds the item limit")
        if not isinstance(limits, Mapping):
            raise ValueError("observation resource_limits must be a mapping")
        values = dict(mapping)
        values["cpu_affinity"] = tuple(affinity)
        values["resource_limits"] = ResourceLimits.from_mapping(limits)
        return cls(**values)


_CHALLENGE_KEYS: Final = frozenset(
    {
        "capability_sha256",
        "connection_session_id",
        "controller_deadline_monotonic_ns",
        "controller_issued_monotonic_ns",
        "nonce",
        "purpose",
        "schema",
        "sequence",
    }
)


@dataclass(frozen=True)
class Challenge:
    purpose: ChallengePurpose
    sequence: int
    nonce: str
    connection_session_id: str
    controller_issued_monotonic_ns: int
    controller_deadline_monotonic_ns: int
    capability_sha256: str | None

    def __post_init__(self) -> None:
        if not isinstance(self.purpose, ChallengePurpose):
            raise ValueError("challenge purpose is invalid")
        _require_int("sequence", self.sequence, minimum=1, maximum=_MAX_INT64)
        if not isinstance(self.nonce, str) or _NONCE_RE.fullmatch(self.nonce) is None:
            raise ValueError("challenge nonce must be 32 bytes of lowercase hex")
        if self.nonce == "0" * 64:
            raise ValueError("challenge nonce must not be all zero")
        if (
            not isinstance(self.connection_session_id, str)
            or _NONCE_RE.fullmatch(self.connection_session_id) is None
            or self.connection_session_id == "0" * 64
        ):
            raise ValueError("connection_session_id must be nonzero 32-byte lowercase hex")
        issued = _require_int(
            "controller_issued_monotonic_ns",
            self.controller_issued_monotonic_ns,
            minimum=0,
            maximum=_MAX_INT64,
        )
        deadline = _require_int(
            "controller_deadline_monotonic_ns",
            self.controller_deadline_monotonic_ns,
            minimum=0,
            maximum=_MAX_INT64,
        )
        if deadline <= issued or deadline - issued > _MAX_CHALLENGE_WINDOW_NS:
            raise ValueError("challenge validity window is invalid")
        if self.purpose is ChallengePurpose.IDENTITY:
            if self.capability_sha256 is not None:
                raise ValueError("identity challenge cannot carry a capability")
        else:
            _require_sha256("capability_sha256", self.capability_sha256)

    def to_mapping(self) -> dict[str, Any]:
        return {
            "capability_sha256": self.capability_sha256,
            "connection_session_id": self.connection_session_id,
            "controller_deadline_monotonic_ns": self.controller_deadline_monotonic_ns,
            "controller_issued_monotonic_ns": self.controller_issued_monotonic_ns,
            "nonce": self.nonce,
            "purpose": self.purpose.value,
            "schema": CHALLENGE_SCHEMA,
            "sequence": self.sequence,
        }

    @property
    def identity_sha256(self) -> str:
        return _identity(self.to_mapping())

    @classmethod
    def from_mapping(cls, mapping: Mapping[str, Any]) -> Challenge:
        _require_exact_keys(mapping, _CHALLENGE_KEYS, "challenge")
        if mapping["schema"] != CHALLENGE_SCHEMA:
            raise ValueError("challenge schema is invalid")
        try:
            purpose = ChallengePurpose(mapping["purpose"])
        except (TypeError, ValueError) as exc:
            raise ValueError("challenge purpose is invalid") from exc
        return cls(
            purpose=purpose,
            sequence=mapping["sequence"],
            nonce=mapping["nonce"],
            connection_session_id=mapping["connection_session_id"],
            controller_issued_monotonic_ns=mapping["controller_issued_monotonic_ns"],
            controller_deadline_monotonic_ns=mapping["controller_deadline_monotonic_ns"],
            capability_sha256=mapping["capability_sha256"],
        )


_ATTESTATION_KEYS: Final = frozenset(
    {
        "authority_sha256",
        "challenge",
        "execution_target",
        "observation",
        "schema",
        "signature_hex",
    }
)


@dataclass(frozen=True)
class AttestationEnvelope:
    challenge: Challenge
    observation: SessionObservation
    authority_sha256: str
    execution_target: ExecutionTarget
    signature_hex: str

    def __post_init__(self) -> None:
        if type(self.challenge) is not Challenge:
            raise ValueError("attestation challenge must be a Challenge object")
        if type(self.observation) is not SessionObservation:
            raise ValueError("attestation observation must be a SessionObservation object")
        if type(self.execution_target) is not ExecutionTarget:
            raise ValueError("attestation target must be an ExecutionTarget object")
        _require_sha256("authority_sha256", self.authority_sha256)
        if (
            not isinstance(self.signature_hex, str)
            or len(self.signature_hex) != 128
            or self.signature_hex.lower() != self.signature_hex
        ):
            raise ValueError("signature must be lowercase 64-byte P1363 hex")
        try:
            decoded = bytes.fromhex(self.signature_hex)
        except ValueError as exc:
            raise ValueError("signature is not hexadecimal") from exc
        if len(decoded) != 64:
            raise ValueError("signature length is invalid")

    def signing_mapping(self) -> dict[str, Any]:
        return {
            "authority_sha256": self.authority_sha256,
            "challenge": self.challenge.to_mapping(),
            "execution_target": self.execution_target.to_mapping(),
            "observation": self.observation.to_mapping(),
            "schema": ATTESTATION_SCHEMA,
        }

    @property
    def signing_bytes(self) -> bytes:
        return _canonical_bytes(self.signing_mapping())

    @classmethod
    def from_mapping(cls, mapping: Mapping[str, Any]) -> AttestationEnvelope:
        _require_exact_keys(mapping, _ATTESTATION_KEYS, "attestation")
        if mapping["schema"] != ATTESTATION_SCHEMA:
            raise ValueError("attestation schema is invalid")
        challenge = mapping["challenge"]
        observation = mapping["observation"]
        target = mapping["execution_target"]
        if not isinstance(challenge, Mapping):
            raise ValueError("challenge must be a mapping")
        if not isinstance(observation, Mapping):
            raise ValueError("observation must be a mapping")
        if not isinstance(target, Mapping):
            raise ValueError("execution_target must be a mapping")
        return cls(
            challenge=Challenge.from_mapping(challenge),
            observation=SessionObservation.from_mapping(observation),
            authority_sha256=mapping["authority_sha256"],
            execution_target=ExecutionTarget.from_mapping(target),
            signature_hex=mapping["signature_hex"],
        )


def attestation_signing_bytes(
    *,
    challenge: Mapping[str, Any],
    observation: Mapping[str, Any],
    authority_sha256: str,
    execution_target: Mapping[str, Any],
) -> bytes:
    """Return the exact bytes a node group key must sign.

    All members are parsed strictly before canonicalization.  Expected trust pins are not
    accepted by this function and therefore cannot be imported from the candidate.
    """

    parsed_challenge = Challenge.from_mapping(challenge)
    parsed_observation = SessionObservation.from_mapping(observation)
    parsed_target = ExecutionTarget.from_mapping(execution_target)
    _require_sha256("authority_sha256", authority_sha256)
    return _canonical_bytes(
        {
            "authority_sha256": authority_sha256,
            "challenge": parsed_challenge.to_mapping(),
            "execution_target": parsed_target.to_mapping(),
            "observation": parsed_observation.to_mapping(),
            "schema": ATTESTATION_SCHEMA,
        }
    )


def parse_attestation_json(
    document: bytes,
    _loads: Callable[..., Any] = _json_loads,
    _canonicalize: Callable[[Any], bytes] = _canonical_bytes,
    _validate_shape: Callable[[Any], None] = _validate_json_shape,
) -> Mapping[str, Any]:
    """Parse one strict JSON object, rejecting duplicate keys and non-finite numbers."""

    if (
        not isinstance(document, bytes)
        or not document
        or len(document) > MAX_ATTESTATION_JSON_BYTES
    ):
        raise ValueError("attestation JSON byte length is invalid")

    def reject_duplicate_pairs(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
        result: dict[str, Any] = {}
        for key, value in pairs:
            if key in result:
                raise ValueError(f"duplicate JSON member: {key}")
            result[key] = value
        return result

    def reject_constant(value: str) -> NoReturn:
        raise ValueError(f"non-finite JSON number: {value}")

    try:
        value = _loads(
            document.decode("utf-8", errors="strict"),
            object_pairs_hook=reject_duplicate_pairs,
            parse_constant=reject_constant,
        )
    except (RecursionError, UnicodeDecodeError, ValueError) as exc:
        raise ValueError("attestation JSON is not strict canonical data") from exc
    if not isinstance(value, Mapping):
        raise ValueError("attestation JSON root must be an object")
    _validate_shape(value)
    # Canonical byte equality prevents whitespace, alternate escaping, and number aliases.
    if _canonicalize(value) != document:
        raise ValueError("attestation JSON is not in canonical form")
    return value


@dataclass(frozen=True)
class CapabilityGrant:
    authority_sha256: str
    authority_authentication: AuthorityAuthentication
    authority_receipt_provenance_identity_sha256: str
    authenticated: bool
    challenge_sha256: str
    connection_session_id: str
    session_identity_sha256: str
    execution_target_sha256: str
    controller_received_monotonic_ns: int
    controller_round_trip_ns: int
    remote_observed_monotonic_ns: int

    def __post_init__(self) -> None:
        if self.authority_authentication is not AuthorityAuthentication.CALLER_ASSERTED:
            raise ValueError("this public contract cannot create formally authenticated grants")
        if self.authenticated is not False:
            raise ValueError("caller-asserted grants must remain unauthenticated")
        for name, value in (
            ("authority_sha256", self.authority_sha256),
            (
                "authority_receipt_provenance_identity_sha256",
                self.authority_receipt_provenance_identity_sha256,
            ),
            ("challenge_sha256", self.challenge_sha256),
            ("connection_session_id", self.connection_session_id),
            ("session_identity_sha256", self.session_identity_sha256),
            ("execution_target_sha256", self.execution_target_sha256),
        ):
            _require_sha256(name, value)
        _require_int(
            "controller_received_monotonic_ns",
            self.controller_received_monotonic_ns,
            minimum=0,
            maximum=_MAX_INT64,
        )
        _require_int(
            "controller_round_trip_ns",
            self.controller_round_trip_ns,
            minimum=0,
            maximum=_MAX_CHALLENGE_WINDOW_NS,
        )
        _require_int(
            "remote_observed_monotonic_ns",
            self.remote_observed_monotonic_ns,
            minimum=0,
            maximum=_MAX_INT64,
        )

    def to_mapping(self) -> dict[str, Any]:
        return {
            "authority_sha256": self.authority_sha256,
            "authority_authentication": self.authority_authentication.value,
            "authority_receipt_provenance_identity_sha256": (
                self.authority_receipt_provenance_identity_sha256
            ),
            "authenticated": self.authenticated,
            "challenge_sha256": self.challenge_sha256,
            "connection_session_id": self.connection_session_id,
            "controller_received_monotonic_ns": self.controller_received_monotonic_ns,
            "controller_round_trip_ns": self.controller_round_trip_ns,
            "execution_target_sha256": self.execution_target_sha256,
            "remote_observed_monotonic_ns": self.remote_observed_monotonic_ns,
            "schema": CAPABILITY_SCHEMA,
            "session_identity_sha256": self.session_identity_sha256,
            "submission_eligible": False,
        }

    @property
    def identity_sha256(self) -> str:
        return _identity(self.to_mapping())

    @property
    def local_execution_enabled(self) -> bool:
        return False


@dataclass(frozen=True)
class RuntimeHandoff:
    authority_authentication: AuthorityAuthentication
    authority_receipt_provenance_identity_sha256: str
    authenticated: bool
    connection_session_id: str
    guard_pid: int
    guard_start_ticks: int
    execution_target_sha256: str
    expected_plan_sha256: str
    expected_runtime_sha256: str
    expected_science_source_sha256: str
    first_periodic_receive_deadline_controller_monotonic_ns: int

    def __post_init__(self) -> None:
        if self.authority_authentication is not AuthorityAuthentication.CALLER_ASSERTED:
            raise ValueError("this public contract cannot create formally authenticated handoffs")
        if self.authenticated is not False:
            raise ValueError("caller-asserted handoffs must remain unauthenticated")
        for name, value in (
            (
                "authority_receipt_provenance_identity_sha256",
                self.authority_receipt_provenance_identity_sha256,
            ),
            ("connection_session_id", self.connection_session_id),
            ("execution_target_sha256", self.execution_target_sha256),
            ("expected_plan_sha256", self.expected_plan_sha256),
            ("expected_runtime_sha256", self.expected_runtime_sha256),
            ("expected_science_source_sha256", self.expected_science_source_sha256),
        ):
            _require_sha256(name, value)
        _require_int("guard_pid", self.guard_pid, minimum=1, maximum=(1 << 31) - 1)
        _require_int("guard_start_ticks", self.guard_start_ticks, minimum=1, maximum=_MAX_INT64)
        _require_int(
            "first_periodic_receive_deadline_controller_monotonic_ns",
            self.first_periodic_receive_deadline_controller_monotonic_ns,
            minimum=1,
            maximum=_MAX_INT64,
        )

    def to_mapping(self) -> dict[str, Any]:
        return {
            "authority_authentication": self.authority_authentication.value,
            "authority_receipt_provenance_identity_sha256": (
                self.authority_receipt_provenance_identity_sha256
            ),
            "authenticated": self.authenticated,
            "connection_session_id": self.connection_session_id,
            "execution_target_sha256": self.execution_target_sha256,
            "expected_plan_sha256": self.expected_plan_sha256,
            "expected_runtime_sha256": self.expected_runtime_sha256,
            "expected_science_source_sha256": self.expected_science_source_sha256,
            "first_periodic_receive_deadline_controller_monotonic_ns": (
                self.first_periodic_receive_deadline_controller_monotonic_ns
            ),
            "guard_pid": self.guard_pid,
            "guard_start_ticks": self.guard_start_ticks,
            "periodic_revalidation_required": True,
            "required_pid_continuity": "runtime-pid-and-start-ticks-equal-attested-guard",
            "schema": RUNTIME_HANDOFF_SCHEMA,
            "submission_eligible": False,
        }

    @property
    def identity_sha256(self) -> str:
        return _identity(self.to_mapping())


@dataclass(frozen=True)
class PreExecAuthorization:
    authority_authentication: AuthorityAuthentication
    authority_receipt_provenance_identity_sha256: str
    authenticated: bool
    capability_sha256: str
    challenge_sha256: str
    observation_sha256: str
    execution_target_sha256: str
    connection_session_id: str
    authorized_controller_received_monotonic_ns: int
    controller_round_trip_ns: int
    remote_observed_monotonic_ns: int
    valid_until_controller_monotonic_ns: int
    next_operation: str
    runtime_handoff: RuntimeHandoff

    def __post_init__(self) -> None:
        if self.authority_authentication is not AuthorityAuthentication.CALLER_ASSERTED:
            raise ValueError(
                "this public contract cannot create formally authenticated authorizations"
            )
        if self.authenticated is not False:
            raise ValueError("caller-asserted authorizations must remain unauthenticated")
        for name, value in (
            (
                "authority_receipt_provenance_identity_sha256",
                self.authority_receipt_provenance_identity_sha256,
            ),
            ("capability_sha256", self.capability_sha256),
            ("challenge_sha256", self.challenge_sha256),
            ("observation_sha256", self.observation_sha256),
            ("execution_target_sha256", self.execution_target_sha256),
            ("connection_session_id", self.connection_session_id),
        ):
            _require_sha256(name, value)
        authorized = _require_int(
            "authorized_controller_received_monotonic_ns",
            self.authorized_controller_received_monotonic_ns,
            minimum=0,
            maximum=_MAX_INT64,
        )
        _require_int(
            "controller_round_trip_ns",
            self.controller_round_trip_ns,
            minimum=0,
            maximum=_MAX_CHALLENGE_WINDOW_NS,
        )
        _require_int(
            "remote_observed_monotonic_ns",
            self.remote_observed_monotonic_ns,
            minimum=0,
            maximum=_MAX_INT64,
        )
        valid_until = _require_int(
            "valid_until_controller_monotonic_ns",
            self.valid_until_controller_monotonic_ns,
            minimum=1,
            maximum=_MAX_INT64,
        )
        if not authorized < valid_until <= authorized + MAX_AUTHORIZATION_VALIDITY_NS:
            raise ValueError("pre-exec authorization validity window is invalid")
        if self.next_operation != NEXT_OPERATION:
            raise ValueError("pre-exec authorization next operation is invalid")
        if type(self.runtime_handoff) is not RuntimeHandoff:
            raise ValueError("runtime_handoff must be a RuntimeHandoff object")
        if self.runtime_handoff.connection_session_id != self.connection_session_id:
            raise ValueError("runtime handoff connection session differs from authorization")
        if self.runtime_handoff.execution_target_sha256 != self.execution_target_sha256:
            raise ValueError("runtime handoff execution target differs from authorization")
        if (
            self.runtime_handoff.authority_authentication is not self.authority_authentication
            or self.runtime_handoff.authenticated is not self.authenticated
            or self.runtime_handoff.authority_receipt_provenance_identity_sha256
            != self.authority_receipt_provenance_identity_sha256
        ):
            raise ValueError("runtime handoff authority provenance differs from authorization")

    def to_mapping(self) -> dict[str, Any]:
        return {
            "authority_authentication": self.authority_authentication.value,
            "authority_receipt_provenance_identity_sha256": (
                self.authority_receipt_provenance_identity_sha256
            ),
            "authenticated": self.authenticated,
            "authorized_controller_received_monotonic_ns": (
                self.authorized_controller_received_monotonic_ns
            ),
            "capability_sha256": self.capability_sha256,
            "challenge_sha256": self.challenge_sha256,
            "connection_session_id": self.connection_session_id,
            "controller_round_trip_ns": self.controller_round_trip_ns,
            "execution_target_sha256": self.execution_target_sha256,
            "next_operation": self.next_operation,
            "observation_sha256": self.observation_sha256,
            "remote_observed_monotonic_ns": self.remote_observed_monotonic_ns,
            "runtime_handoff": self.runtime_handoff.to_mapping(),
            "schema": AUTHORIZATION_SCHEMA,
            "submission_eligible": False,
            "valid_until_controller_monotonic_ns": self.valid_until_controller_monotonic_ns,
        }

    @property
    def identity_sha256(self) -> str:
        return _identity(self.to_mapping())

    @property
    def local_execution_enabled(self) -> bool:
        return False

    def is_valid_at(self, controller_monotonic_ns: int) -> bool:
        """Check only the recorded time window, never live connection authorization."""

        value = _require_int(
            "controller_monotonic_ns",
            controller_monotonic_ns,
            minimum=0,
            maximum=_MAX_INT64,
        )
        return (
            self.authorized_controller_received_monotonic_ns
            <= value
            <= (self.valid_until_controller_monotonic_ns)
        )


@dataclass(frozen=True)
class PeriodicRevalidationReceipt:
    authority_authentication: AuthorityAuthentication
    authority_receipt_provenance_identity_sha256: str
    authenticated: bool
    capability_sha256: str
    challenge_sha256: str
    observation_sha256: str
    connection_session_id: str
    controller_received_monotonic_ns: int
    controller_round_trip_ns: int
    remote_observed_monotonic_ns: int

    def __post_init__(self) -> None:
        if self.authority_authentication is not AuthorityAuthentication.CALLER_ASSERTED:
            raise ValueError("this public contract cannot create formally authenticated receipts")
        if self.authenticated is not False:
            raise ValueError("caller-asserted receipts must remain unauthenticated")
        for name, value in (
            (
                "authority_receipt_provenance_identity_sha256",
                self.authority_receipt_provenance_identity_sha256,
            ),
            ("capability_sha256", self.capability_sha256),
            ("challenge_sha256", self.challenge_sha256),
            ("observation_sha256", self.observation_sha256),
            ("connection_session_id", self.connection_session_id),
        ):
            _require_sha256(name, value)
        _require_int(
            "controller_received_monotonic_ns",
            self.controller_received_monotonic_ns,
            minimum=0,
            maximum=_MAX_INT64,
        )
        _require_int(
            "controller_round_trip_ns",
            self.controller_round_trip_ns,
            minimum=0,
            maximum=_MAX_CHALLENGE_WINDOW_NS,
        )
        _require_int(
            "remote_observed_monotonic_ns",
            self.remote_observed_monotonic_ns,
            minimum=0,
            maximum=_MAX_INT64,
        )

    def to_mapping(self) -> dict[str, Any]:
        return {
            "authority_authentication": self.authority_authentication.value,
            "authority_receipt_provenance_identity_sha256": (
                self.authority_receipt_provenance_identity_sha256
            ),
            "authenticated": self.authenticated,
            "capability_sha256": self.capability_sha256,
            "challenge_sha256": self.challenge_sha256,
            "connection_session_id": self.connection_session_id,
            "controller_received_monotonic_ns": self.controller_received_monotonic_ns,
            "controller_round_trip_ns": self.controller_round_trip_ns,
            "observation_sha256": self.observation_sha256,
            "remote_observed_monotonic_ns": self.remote_observed_monotonic_ns,
            "schema": PERIODIC_RECEIPT_SCHEMA,
            "submission_eligible": False,
        }

    @property
    def identity_sha256(self) -> str:
        return _identity(self.to_mapping())


def _draw_entropy_hex(source: Callable[[int], bytes], *, purpose: bytes) -> str:
    try:
        raw = source(_ENTROPY_BYTES)
    except BaseException as exc:
        raise ValueError("CSPRNG did not return challenge entropy") from exc
    if type(raw) is not bytes or len(raw) != _ENTROPY_BYTES or raw == b"\x00" * _ENTROPY_BYTES:
        raise ValueError("CSPRNG output must be exactly 32 nonzero bytes")
    return _sha256(purpose + b"\x00" + raw).hexdigest()


def _register_connection_session_id(entropy_identity: str) -> str:
    global _CONNECTION_SESSION_SEQUENCE  # noqa: PLW0603 - lock-protected process epoch
    with _CONNECTION_SESSION_SEQUENCE_LOCK:
        if _CONNECTION_SESSION_SEQUENCE >= _MAX_INT64:
            raise ValueError("connection-session sequence reached its fail-closed limit")
        _CONNECTION_SESSION_SEQUENCE += 1
        sequence = _CONNECTION_SESSION_SEQUENCE
    return _sha256(
        b"hpc-guard-registered-connection-session-v1\x00"
        + bytes.fromhex(entropy_identity)
        + sequence.to_bytes(8, "big")
    ).hexdigest()


class SameSessionNodeGuard:
    """Stateful verifier for one requested node on one persistent SSH channel."""

    def __init__(
        self,
        *,
        trusted_authority: TrustedAuthority,
        requested_hostname: str,
        _entropy_source: Callable[[int], bytes] = _token_bytes,
    ) -> None:
        if type(trusted_authority) is not TrustedAuthority:
            raise ValueError("trusted_authority must be a caller-asserted authority object")
        if not callable(_entropy_source):
            raise ValueError("entropy source must be callable")
        self._trusted = trusted_authority
        self._endpoint = trusted_authority.pins.endpoint(requested_hostname)
        self._entropy_source = _entropy_source
        self._state_lock = _RLock()
        connection_session_entropy = _draw_entropy_hex(
            _entropy_source, purpose=b"hpc-guard-connection-session-v1"
        )
        self._connection_session_id = _register_connection_session_id(connection_session_entropy)
        self._disposition = Disposition.NO_SCIENCE
        self._capability: CapabilityGrant | None = None
        self._initial_observation: SessionObservation | None = None
        self._last_remote_observed_ns: int | None = None
        self._last_controller_issued_ns: int | None = None
        self._last_controller_received_ns: int | None = None
        self._outstanding: Challenge | None = None
        self._used_nonces: set[str] = set()
        self._sequence = 0
        self._pre_exec_authorization: PreExecAuthorization | None = None
        self._connection_closed = False

    @property
    def disposition(self) -> Disposition:
        with self._state_lock:
            return self._disposition

    @property
    def retry_permitted(self) -> bool:
        with self._state_lock:
            return self._capability is None and self._disposition is Disposition.NO_SCIENCE

    @property
    def capability(self) -> CapabilityGrant | None:
        with self._state_lock:
            return self._capability

    @property
    def connection_session_id(self) -> str:
        with self._state_lock:
            return self._connection_session_id

    @property
    def pre_exec_authorization(self) -> PreExecAuthorization | None:
        with self._state_lock:
            return self._pre_exec_authorization

    def _set_failure_disposition(
        self, *, close_connection: bool = False
    ) -> tuple[Disposition, bool]:
        self._outstanding = None
        if close_connection:
            self._connection_closed = True
        if self._capability is None:
            self._disposition = Disposition.NO_SCIENCE
            return self._disposition, True
        self._disposition = Disposition.UNKNOWN_ACTIVE
        return self._disposition, False

    def _reject(self, reason: str, *, close_connection: bool = False) -> NoReturn:
        disposition, retry_permitted = self._set_failure_disposition(
            close_connection=close_connection
        )
        raise GuardRejected(reason, disposition, retry_permitted)

    def _reject_exception(self, prefix: str, exc: BaseException) -> NoReturn:
        # Set the safety state before touching attacker-controlled exception formatting.
        disposition, retry_permitted = self._set_failure_disposition()
        try:
            detail = str(exc)
        except BaseException:
            detail = type(exc).__name__
        if not detail:
            detail = type(exc).__name__
        reason = f"{prefix}: {detail}"[:512]
        raise GuardRejected(reason, disposition, retry_permitted) from exc

    def _new_challenge_nonce(self) -> str:
        for _attempt in range(_MAX_ENTROPY_ATTEMPTS):
            nonce = _draw_entropy_hex(self._entropy_source, purpose=b"hpc-guard-challenge-nonce-v1")
            if nonce not in self._used_nonces:
                return nonce
        raise ValueError("CSPRNG repeated challenge entropy")

    @_serialized_transition
    def issue_challenge(
        self,
        *,
        purpose: ChallengePurpose,
        controller_issued_monotonic_ns: int,
        controller_deadline_monotonic_ns: int,
    ) -> Challenge:
        try:
            if self._connection_closed:
                raise ValueError("connection session is closed and cannot be reused")
            if self._disposition is Disposition.UNKNOWN_ACTIVE:
                raise ValueError("session is already UNKNOWN_ACTIVE")
            if self._outstanding is not None:
                raise ValueError("an earlier challenge remains outstanding")
            if self._sequence >= MAX_CHALLENGES:
                raise ValueError("maximum challenges per connection session reached")
            issued = _require_int(
                "controller_issued_monotonic_ns",
                controller_issued_monotonic_ns,
                minimum=0,
                maximum=_MAX_INT64,
            )
            if self._last_controller_issued_ns is not None and (
                issued <= self._last_controller_issued_ns
            ):
                raise ValueError("controller challenge issue time did not increase")
            if self._last_controller_received_ns is not None and (
                issued <= self._last_controller_received_ns
            ):
                raise ValueError("controller issue time did not follow the prior receive")
            if purpose is ChallengePurpose.IDENTITY:
                if self._capability is not None:
                    raise ValueError("identity challenge follows a capability grant")
                capability_sha256 = None
            elif purpose is ChallengePurpose.PRE_EXEC:
                if self._capability is None:
                    raise ValueError("post-grant challenge requested before capability")
                if self._pre_exec_authorization is not None:
                    raise ValueError("pre-exec challenge follows an authorization")
                capability_sha256 = self._capability.identity_sha256
                if self._last_controller_received_ns is None:
                    raise ValueError("post-grant challenge lacks a controller receive time")
                heartbeat_ns = self._trusted.pins.execution_target.limits.heartbeat_seconds * 10**9
                if issued > self._last_controller_received_ns + heartbeat_ns:
                    raise ValueError("controller receive heartbeat deadline was already exceeded")
            elif purpose is ChallengePurpose.PERIODIC:
                if self._capability is None or self._pre_exec_authorization is None:
                    raise ValueError("periodic challenge precedes pre-exec authorization")
                capability_sha256 = self._capability.identity_sha256
                if self._last_controller_received_ns is None:
                    raise ValueError("periodic challenge lacks a controller receive time")
                heartbeat_ns = self._trusted.pins.execution_target.limits.heartbeat_seconds * 10**9
                if issued > self._last_controller_received_ns + heartbeat_ns:
                    raise ValueError("controller receive heartbeat deadline was already exceeded")
            else:
                raise ValueError("challenge purpose is not a supported enum member")
            nonce = self._new_challenge_nonce()
            self._sequence += 1
            challenge = Challenge(
                purpose=purpose,
                sequence=self._sequence,
                nonce=nonce,
                connection_session_id=self._connection_session_id,
                controller_issued_monotonic_ns=issued,
                controller_deadline_monotonic_ns=controller_deadline_monotonic_ns,
                capability_sha256=capability_sha256,
            )
            self._used_nonces.add(nonce)
            self._outstanding = challenge
            self._last_controller_issued_ns = issued
            return challenge
        except GuardRejected:
            raise
        except BaseException as exc:
            self._reject_exception("challenge rejected", exc)

    def _verify_observation(self, observation: SessionObservation) -> None:
        pins = self._trusted.pins
        if (
            observation.hostname != self._endpoint.hostname
            or observation.ipv4 != self._endpoint.ipv4
            or observation.interface != self._endpoint.interface
        ):
            raise ValueError("node hostname/IP/interface differs from independent pins")
        expected_hashes = (
            ("runtime", observation.runtime_sha256, pins.runtime_sha256),
            ("plan", observation.plan_sha256, pins.plan_sha256),
            ("science source", observation.science_source_sha256, pins.science_source_sha256),
            ("guard source", observation.guard_source_sha256, pins.guard_source_sha256),
            ("verifier ABI", observation.verifier_abi_sha256, pins.verifier_abi_sha256),
            (
                "verifier implementation",
                observation.verifier_implementation_sha256,
                pins.verifier_implementation_sha256,
            ),
        )
        for label, actual, expected in expected_hashes:
            if actual != expected:
                raise ValueError(f"{label} identity differs from independent pins")
        if observation.uid != pins.expected_uid or observation.gid != pins.expected_gid:
            raise ValueError("uid/gid differs from the authority policy")
        target = pins.execution_target
        if observation.cpu_affinity != target.cpu_affinity:
            raise ValueError("CPU affinity differs from independently pinned target")
        if observation.resource_limits != target.limits:
            raise ValueError("resource limits differ from independently pinned target")
        if self._initial_observation is not None:
            if (
                observation.stable_identity_sha256
                != self._initial_observation.stable_identity_sha256
            ):
                raise ValueError("same-session stable observation changed")
            if (
                self._last_remote_observed_ns is None
                or observation.remote_observed_monotonic_ns <= self._last_remote_observed_ns
            ):
                raise ValueError("remote observation time did not increase")

    def _consume_attestation(
        self,
        candidate: bytes,
        *,
        controller_received_monotonic_ns: int,
        expected_purpose: ChallengePurpose,
        _parse_attestation: Callable[[bytes], Mapping[str, Any]] = parse_attestation_json,
        _parse_envelope: Callable[[Mapping[str, Any]], AttestationEnvelope] = (
            AttestationEnvelope.from_mapping
        ),
        _verify_signature: Callable[[GroupPublicKey, bytes, str], bool] = _FIXED_ECDSA_VERIFIER,
    ) -> AttestationEnvelope:
        if self._connection_closed:
            raise ValueError("connection session is closed and cannot accept attestations")
        if self._disposition is Disposition.UNKNOWN_ACTIVE:
            raise ValueError("session is UNKNOWN_ACTIVE and cannot accept attestations")
        if self._outstanding is None:
            raise ValueError("no challenge is outstanding")
        expected_challenge = self._outstanding
        # Consume before parsing or signature work: a malformed/replayed response gets no retry.
        self._outstanding = None
        received = _require_int(
            "controller_received_monotonic_ns",
            controller_received_monotonic_ns,
            minimum=0,
            maximum=_MAX_INT64,
        )
        if received < expected_challenge.controller_issued_monotonic_ns:
            raise ValueError("controller receive time predates controller issue time")
        previous_controller_received = self._last_controller_received_ns
        if previous_controller_received is not None:
            if received <= previous_controller_received:
                raise ValueError("controller receive time did not increase")
        # Controller time remains monotonic across malformed pre-grant replies and retries.
        self._last_controller_received_ns = received
        if received > expected_challenge.controller_deadline_monotonic_ns:
            raise ValueError("challenge response timed out")
        if previous_controller_received is not None and self._capability is not None:
            heartbeat_ns = self._trusted.pins.execution_target.limits.heartbeat_seconds * 10**9
            if received > previous_controller_received + heartbeat_ns:
                raise ValueError("controller receive heartbeat interval was exceeded")
        if type(candidate) is not bytes:
            raise ValueError("attestation transport must be immutable canonical JSON bytes")
        envelope = _parse_envelope(_parse_attestation(candidate))
        if envelope.challenge.identity_sha256 != expected_challenge.identity_sha256:
            raise ValueError("attestation answers a different challenge")
        if envelope.challenge.purpose is not expected_purpose:
            raise ValueError("attestation answers the wrong challenge purpose")
        if envelope.challenge.connection_session_id != self._connection_session_id:
            raise ValueError("attestation belongs to a different connection session")
        pins = self._trusted.pins
        if envelope.authority_sha256 != self._trusted.caller_asserted_authority_sha256:
            raise ValueError("candidate authority identity differs from the caller assertion")
        if envelope.execution_target != pins.execution_target:
            raise ValueError("candidate execution target differs from independent pins")
        if not _verify_signature(
            pins.group_public_key, envelope.signing_bytes, envelope.signature_hex
        ):
            raise ValueError("ECDSA group signature is invalid or non-canonical")
        self._verify_observation(envelope.observation)
        return envelope

    @_serialized_transition
    def accept_identity(
        self, candidate: bytes, *, controller_received_monotonic_ns: int
    ) -> CapabilityGrant:
        try:
            if self._capability is not None:
                raise ValueError("identity was already granted")
            envelope = self._consume_attestation(
                candidate,
                controller_received_monotonic_ns=controller_received_monotonic_ns,
                expected_purpose=ChallengePurpose.IDENTITY,
            )
            capability = CapabilityGrant(
                authority_sha256=self._trusted.caller_asserted_authority_sha256,
                authority_authentication=self._trusted.authentication,
                authority_receipt_provenance_identity_sha256=(
                    self._trusted.receipt_provenance.identity_sha256
                ),
                authenticated=self._trusted.authenticated,
                challenge_sha256=envelope.challenge.identity_sha256,
                connection_session_id=self._connection_session_id,
                session_identity_sha256=envelope.observation.stable_identity_sha256,
                execution_target_sha256=self._trusted.pins.execution_target.identity_sha256,
                controller_received_monotonic_ns=controller_received_monotonic_ns,
                controller_round_trip_ns=(
                    controller_received_monotonic_ns
                    - envelope.challenge.controller_issued_monotonic_ns
                ),
                remote_observed_monotonic_ns=(envelope.observation.remote_observed_monotonic_ns),
            )
            self._initial_observation = envelope.observation
            self._last_remote_observed_ns = envelope.observation.remote_observed_monotonic_ns
            self._last_controller_received_ns = controller_received_monotonic_ns
            self._capability = capability
            self._disposition = Disposition.CAPABILITY_GRANTED
            return capability
        except GuardRejected:
            raise
        except BaseException as exc:
            self._reject_exception("identity attestation rejected", exc)

    @_serialized_transition
    def authorize_pre_exec(
        self, candidate: bytes, *, controller_received_monotonic_ns: int
    ) -> PreExecAuthorization:
        try:
            if self._capability is None:
                raise ValueError("no capability exists")
            if self._pre_exec_authorization is not None:
                raise ValueError("pre-exec authorization was already issued")
            envelope = self._consume_attestation(
                candidate,
                controller_received_monotonic_ns=controller_received_monotonic_ns,
                expected_purpose=ChallengePurpose.PRE_EXEC,
            )
            validity = self._trusted.pins.authorization_validity_ns
            heartbeat_ns = self._trusted.pins.execution_target.limits.heartbeat_seconds * 10**9
            if controller_received_monotonic_ns > _MAX_INT64 - max(validity, heartbeat_ns):
                raise ValueError("authorization or runtime heartbeat deadline overflows int64")
            handoff = RuntimeHandoff(
                authority_authentication=self._trusted.authentication,
                authority_receipt_provenance_identity_sha256=(
                    self._trusted.receipt_provenance.identity_sha256
                ),
                authenticated=self._trusted.authenticated,
                connection_session_id=self._connection_session_id,
                guard_pid=envelope.observation.guard_pid,
                guard_start_ticks=envelope.observation.guard_start_ticks,
                execution_target_sha256=envelope.execution_target.identity_sha256,
                expected_plan_sha256=self._trusted.pins.plan_sha256,
                expected_runtime_sha256=self._trusted.pins.runtime_sha256,
                expected_science_source_sha256=self._trusted.pins.science_source_sha256,
                first_periodic_receive_deadline_controller_monotonic_ns=(
                    controller_received_monotonic_ns + heartbeat_ns
                ),
            )
            authorization = PreExecAuthorization(
                authority_authentication=self._trusted.authentication,
                authority_receipt_provenance_identity_sha256=(
                    self._trusted.receipt_provenance.identity_sha256
                ),
                authenticated=self._trusted.authenticated,
                capability_sha256=self._capability.identity_sha256,
                challenge_sha256=envelope.challenge.identity_sha256,
                observation_sha256=envelope.observation.stable_identity_sha256,
                execution_target_sha256=envelope.execution_target.identity_sha256,
                connection_session_id=self._connection_session_id,
                authorized_controller_received_monotonic_ns=(controller_received_monotonic_ns),
                controller_round_trip_ns=(
                    controller_received_monotonic_ns
                    - envelope.challenge.controller_issued_monotonic_ns
                ),
                remote_observed_monotonic_ns=(
                    envelope.observation.remote_observed_monotonic_ns
                ),
                valid_until_controller_monotonic_ns=(controller_received_monotonic_ns + validity),
                next_operation=NEXT_OPERATION,
                runtime_handoff=handoff,
            )
            self._pre_exec_authorization = authorization
            self._last_remote_observed_ns = envelope.observation.remote_observed_monotonic_ns
            self._last_controller_received_ns = controller_received_monotonic_ns
            return authorization
        except GuardRejected:
            raise
        except BaseException as exc:
            self._reject_exception("pre-exec attestation rejected", exc)

    @_serialized_transition
    def accept_periodic_revalidation(
        self, candidate: bytes, *, controller_received_monotonic_ns: int
    ) -> PeriodicRevalidationReceipt:
        try:
            if self._capability is None or self._pre_exec_authorization is None:
                raise ValueError("periodic revalidation precedes pre-exec authorization")
            envelope = self._consume_attestation(
                candidate,
                controller_received_monotonic_ns=controller_received_monotonic_ns,
                expected_purpose=ChallengePurpose.PERIODIC,
            )
            receipt = PeriodicRevalidationReceipt(
                authority_authentication=self._trusted.authentication,
                authority_receipt_provenance_identity_sha256=(
                    self._trusted.receipt_provenance.identity_sha256
                ),
                authenticated=self._trusted.authenticated,
                capability_sha256=self._capability.identity_sha256,
                challenge_sha256=envelope.challenge.identity_sha256,
                observation_sha256=envelope.observation.stable_identity_sha256,
                connection_session_id=self._connection_session_id,
                controller_received_monotonic_ns=controller_received_monotonic_ns,
                controller_round_trip_ns=(
                    controller_received_monotonic_ns
                    - envelope.challenge.controller_issued_monotonic_ns
                ),
                remote_observed_monotonic_ns=(envelope.observation.remote_observed_monotonic_ns),
            )
            self._last_remote_observed_ns = envelope.observation.remote_observed_monotonic_ns
            self._last_controller_received_ns = controller_received_monotonic_ns
            return receipt
        except GuardRejected:
            raise
        except BaseException as exc:
            self._reject_exception("periodic attestation rejected", exc)

    @_serialized_transition
    def report_connection_loss(self) -> NoReturn:
        self._reject("persistent SSH connection was lost", close_connection=True)

    @_serialized_transition
    def report_timeout_or_ambiguity(self, reason: str) -> NoReturn:
        if not isinstance(reason, str) or not reason or len(reason) > 512:
            reason = "unspecified timeout or ambiguity"
        self._reject(reason, close_connection=True)

    @_serialized_transition
    def execute(self, *_args: object, **_kwargs: object) -> NoReturn:
        """Execution is intentionally unavailable in this non-production contract."""

        self._set_failure_disposition()
        raise ProductionDisabled(PRODUCTION_DISABLED_REASON)

    @_serialized_transition
    def connect(self, *_args: object, **_kwargs: object) -> NoReturn:
        """Network access is intentionally unavailable in this local contract."""

        self._set_failure_disposition()
        raise ProductionDisabled(PRODUCTION_DISABLED_REASON)

    @_serialized_transition
    def launch(self, *_args: object, **_kwargs: object) -> NoReturn:
        """Alias kept fail-closed for accidental launcher integration."""

        self._set_failure_disposition()
        raise ProductionDisabled(PRODUCTION_DISABLED_REASON)


def main(argv: Sequence[str] | None = None) -> int:
    """Zero-action CLI; every argument is a rejected attempt to enable behavior."""

    if argv is None:
        from sys import argv as process_argv

        argv = process_argv[1:]
    for _argument in argv:
        return 78
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
