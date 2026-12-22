"""Fail closed unless scientific compute runs inside an approved Slurm job."""

from __future__ import annotations

import os
import re
import socket

ALLOWED_COMPUTE_NODES = frozenset(f"node{index:03d}" for index in range(1, 8))
_SINGLE_NODE_RE = re.compile(r"^(node\d{3})(?:\.[A-Za-z0-9_.-]+)?$", re.IGNORECASE)
_COMPRESSED_NODE_RE = re.compile(r"^node\[([^\]]+)\]$", re.IGNORECASE)
_RANGE_ITEM_RE = re.compile(r"^(\d{3})(?:-(\d{3}))?$")


class SlurmComputeContextError(RuntimeError):
    """Raised when a scientific runner is outside the approved allocation."""


def _split_top_level_csv(value: str) -> list[str]:
    groups: list[str] = []
    start = 0
    depth = 0
    for index, character in enumerate(value):
        if character == "[":
            depth += 1
        elif character == "]":
            depth -= 1
            if depth < 0:
                raise SlurmComputeContextError(f"invalid SLURM_NODELIST syntax: {value!r}")
        elif character == "," and depth == 0:
            groups.append(value[start:index])
            start = index + 1
    if depth != 0:
        raise SlurmComputeContextError(f"invalid SLURM_NODELIST syntax: {value!r}")
    groups.append(value[start:])
    if any(not group for group in groups):
        raise SlurmComputeContextError(f"invalid SLURM_NODELIST syntax: {value!r}")
    return groups


def _parse_single_node(value: str, source: str) -> tuple[str, ...]:
    match = _SINGLE_NODE_RE.fullmatch(value.strip())
    if match is None:
        raise SlurmComputeContextError(
            f"cannot resolve an approved compute node from {source}: {value!r}"
        )
    return (match.group(1).lower(),)


def _parse_slurm_nodelist(value: str) -> tuple[str, ...]:
    compact = "".join(value.split())
    if not compact:
        raise SlurmComputeContextError("SLURM_NODELIST is empty")

    nodes: list[str] = []
    for group in _split_top_level_csv(compact):
        single = _SINGLE_NODE_RE.fullmatch(group)
        if single is not None:
            nodes.append(single.group(1).lower())
            continue
        compressed = _COMPRESSED_NODE_RE.fullmatch(group)
        if compressed is None:
            raise SlurmComputeContextError(f"cannot parse SLURM_NODELIST group: {group!r}")
        for item in compressed.group(1).split(","):
            match = _RANGE_ITEM_RE.fullmatch(item)
            if match is None:
                raise SlurmComputeContextError(f"cannot parse SLURM_NODELIST range: {item!r}")
            first = int(match.group(1))
            last = int(match.group(2) or match.group(1))
            if first > last or last - first > 999:
                raise SlurmComputeContextError(f"invalid SLURM_NODELIST range: {item!r}")
            nodes.extend(f"node{index:03d}" for index in range(first, last + 1))
    if not nodes:
        raise SlurmComputeContextError("SLURM_NODELIST resolved to no nodes")
    return tuple(dict.fromkeys(nodes))


def assert_slurm_compute_context() -> str:
    """Return the verified node set, or raise before scientific work starts."""
    job_id = os.environ.get("SLURM_JOB_ID", "").strip()
    if not job_id:
        raise SlurmComputeContextError("SLURM_JOB_ID is required for scientific compute")

    slurmd_node = os.environ.get("SLURMD_NODENAME", "").strip()
    slurm_nodelist = os.environ.get("SLURM_NODELIST", "").strip()
    if slurmd_node:
        source = "SLURMD_NODENAME"
        nodes = _parse_single_node(slurmd_node, source)
    elif slurm_nodelist:
        source = "SLURM_NODELIST"
        nodes = _parse_slurm_nodelist(slurm_nodelist)
    else:
        source = "hostname"
        nodes = _parse_single_node(socket.gethostname(), source)

    disallowed = sorted(set(nodes).difference(ALLOWED_COMPUTE_NODES))
    if disallowed:
        allowed = ", ".join(sorted(ALLOWED_COMPUTE_NODES))
        raise SlurmComputeContextError(
            f"scientific compute node(s) {', '.join(disallowed)} from {source} are not allowed; "
            f"expected only {allowed}"
        )
    return ",".join(nodes)
