"""Flag internal execution language in active submission-facing Markdown files.

This is principally a project-language boundary check.  It reports likely
internal version, provenance, scheduling, and release-management terms that
should be rewritten as scientific methods or kept in audit records, plus a
small closed set of known estimator labels that are scientifically ambiguous
in this project.
"""

from __future__ import annotations

import argparse
import json
import re
from dataclasses import asdict, dataclass
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_FILES = (
    REPO_ROOT / "manuscript" / "main.md",
    REPO_ROOT / "manuscript" / "supplementary.md",
    REPO_ROOT / "manuscript" / "title_and_abstract.md",
    REPO_ROOT / "manuscript" / "cover_letter.md",
)


@dataclass(frozen=True)
class Rule:
    rule_id: str
    pattern: re.Pattern[str]
    explanation: str


@dataclass(frozen=True)
class Finding:
    path: str
    line: int
    column: int
    rule_id: str
    match: str
    explanation: str
    text: str


RULES = (
    Rule(
        "internal-contract",
        re.compile(r"\b(?:evidence|executable|submission|release)\s+contract\b", re.I),
        "Describe the scientific data, numerical, or comparison criterion instead.",
    ),
    Rule(
        "internal-gate",
        re.compile(r"\b(?:release|evidence|numerical|manuscript|publication)\s+gate\b", re.I),
        "State the prespecified numerical or scientific criterion without project-gate language.",
    ),
    Rule(
        "internal-fingerprint",
        re.compile(r"\bfingerprint(?:s|ed|ing)?\b", re.I),
        "State that methods used identical training observations, graphs, or sensor sets.",
    ),
    Rule(
        "internal-lock",
        re.compile(r"\b(?:lock|locked|locking)\b", re.I),
        "Use selected before evaluation on held-out future observations when "
        "scientifically relevant.",
    ),
    Rule(
        "internal-pipeline",
        re.compile(r"\bpipeline\b", re.I),
        "Use analytical framework, computational procedure, or sequence of analyses.",
    ),
    Rule(
        "internal-qualification",
        re.compile(r"\b(?:certified|certification|eligible|eligibility|qualification)\b", re.I),
        "State the numerical or experimental property that was satisfied.",
    ),
    Rule(
        "internal-approval",
        re.compile(r"\b(?:approval|approved|release status|promotion to evidence)\b", re.I),
        "Keep project approval and release records in the reproducibility archive.",
    ),
    Rule(
        "internal-scheduler",
        re.compile(r"\b(?:Slurm|job\s*(?:ID|number|#)|node00\d)\b", re.I),
        "Keep scheduler and compute-node records in the reproducibility archive.",
    ),
    Rule(
        "internal-prefix",
        re.compile(r"\b(?:output|job|result)\s+prefix\b", re.I),
        "Keep output-name and remote-prefix records in the reproducibility archive.",
    ),
    Rule(
        "internal-hash",
        re.compile(r"\b(?:SHA-?256|launcher hash|solver hash|graph hash|selection hash)\b", re.I),
        "Keep file-identity hashes in the reproducibility archive.",
    ),
    Rule(
        "internal-provisional",
        re.compile(r"\bprovisional(?:ly)?\b", re.I),
        "Do not include incomplete arithmetic or execution-state results in submission materials.",
    ),
    Rule(
        "internal-version-token",
        re.compile(
            r"(?:\b(?:[vV]|r)\d+(?:\.\d+)*\b|_(?:v|r)\d+\b|"
            r"parseval_full_lifted_projector_v\d+|stage2_train_only_multilayer_v\d+)",
        ),
        "Replace internal project versions with a scientific description of the method.",
    ),
    Rule(
        "ambiguous-blue-label",
        re.compile(
            r"\b(?:Linear\s*/\s*BLUE|covariance(?:-based)?\s+BLUE|BLUE\s+reconstruction)\b",
            re.I,
        ),
        "Use train-only sample-LMMSE, graph-bandlimited least squares, or "
        "Gauss--Markov BLUE only when the stated observation and noise assumptions hold.",
    ),
)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "paths",
        nargs="*",
        type=Path,
        help="Submission-facing Markdown files. Defaults to the four active manuscript files.",
    )
    parser.add_argument("--json", action="store_true", help="Emit a JSON finding list.")
    parser.add_argument(
        "--no-fail",
        action="store_true",
        help="Always return exit code 0; useful while auditing an existing draft.",
    )
    return parser.parse_args()


def resolve_paths(paths: list[Path]) -> list[Path]:
    selected = paths or list(DEFAULT_FILES)
    resolved: list[Path] = []
    for path in selected:
        candidate = path if path.is_absolute() else REPO_ROOT / path
        candidate = candidate.resolve()
        if not candidate.is_file():
            raise FileNotFoundError(candidate)
        resolved.append(candidate)
    return resolved


def lint_file(path: Path) -> list[Finding]:
    findings: list[Finding] = []
    for line_number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        for rule in RULES:
            for match in rule.pattern.finditer(line):
                findings.append(
                    Finding(
                        path=path.relative_to(REPO_ROOT).as_posix(),
                        line=line_number,
                        column=match.start() + 1,
                        rule_id=rule.rule_id,
                        match=match.group(0),
                        explanation=rule.explanation,
                        text=line.strip(),
                    )
                )
    return findings


def main() -> int:
    args = parse_args()
    findings = [finding for path in resolve_paths(args.paths) for finding in lint_file(path)]
    if args.json:
        print(json.dumps([asdict(finding) for finding in findings], indent=2, ensure_ascii=False))
    else:
        for finding in findings:
            print(
                f"{finding.path}:{finding.line}:{finding.column}: "
                f"{finding.rule_id}: {finding.match!r}"
            )
            print(f"  {finding.explanation}")
        print(f"submission-language findings: {len(findings)}")
    return 0 if args.no_fail or not findings else 1


if __name__ == "__main__":
    raise SystemExit(main())
