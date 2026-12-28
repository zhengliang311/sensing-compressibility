"""Run one isolated Phase 2D E1 station-year job from a scheduleurm dispatch."""

import argparse
import json
from pathlib import Path
import re
import sys

if __name__ == "__main__":
    sys.dont_write_bytecode = True
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from scripts.v2.verify_phase2d_preregistration import _block_npz


def _digest(text):
    if not re.fullmatch("[a-fA-F0-9]{64}", text):
        raise argparse.ArgumentTypeError("expected a 64-hex SHA-256 digest")
    return text.lower()


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--role", required=True, choices=("train", "eval"))
    for name in ("unit-id", "code-ref", "environment", "attempt-id", "job-id"):
        parser.add_argument("--" + name, required=True)
    parser.add_argument("--journal-path", type=Path, required=True)
    parser.add_argument("--prior-journal-sha256", required=True,
                        type=lambda s: None if s == "none" else _digest(s),
                        help="Last shared journal digest, or 'none' for the first reservation")
    parser.add_argument("--inputs-manifest", type=Path, required=True)
    parser.add_argument("--inputs-ref", required=True, type=_digest,
                        help="Canonical SHA-256 of the independent stage input manifest")
    parser.add_argument("--out-dir", type=Path, required=True)
    parser.add_argument("--custodian-authority-json", type=Path,
                        help="Independent custodian manifest of active grants by role")
    parser.add_argument("--stage-grant-json", type=Path, help="Canonical grant for this stage")
    parser.add_argument("--expected-stage-grant-sha256", type=_digest)
    parser.add_argument("--recovery-of")
    parser.add_argument("--rehearsal-mode", action="store_true",
                        help="Use offline synthetic station-years only")
    train = parser.add_argument_group("training only")
    train.add_argument("--train-dir", type=Path)
    train.add_argument("--verify-inaccessible-path", action="append", type=Path,
                       help="Require this outcome file or directory to be absent or unreadable (repeatable)")
    train.add_argument("--frozen-suite-json", type=Path)
    train.add_argument("--expected-stage3b-sha256", type=_digest)
    evaluation = parser.add_argument_group("evaluation only")
    evaluation.add_argument("--eval-dir", type=Path)
    evaluation.add_argument("--freeze-manifest", type=Path)
    evaluation.add_argument("--expected-freeze-manifest-sha256", type=_digest)
    evaluation.add_argument("--attestation-json", type=Path)
    args = vars(parser.parse_args(argv))
    stage = {}
    paths = args.pop("verify_inaccessible_path")
    if paths:
        if args["role"] != "train":
            parser.error("--verify-inaccessible-path is restricted to --role train")
        stage["verify_inaccessible_paths"] = tuple(paths)
    for role, fields in (("train", ("train_dir", "frozen_suite_json", "expected_stage3b_sha256")),
                         ("eval", ("eval_dir", "freeze_manifest", "expected_freeze_manifest_sha256",
                                   "attestation_json"))):
        for field in fields:
            value = args.pop(field)
            option = "--" + field.replace("_", "-")
            if value is not None:
                if args["role"] != role:
                    parser.error(f"{option} is restricted to --role {role}")
                stage[field] = value
            elif args["role"] == role and field != "expected_stage3b_sha256":
                parser.error(f"--role {role} requires {option}")

    sys.addaudithook(_block_npz)
    from sensingcompress.v2 import phase2d_runner as runner

    job = runner.Dispatch(**args)
    if job.role == "train":
        result = runner.run_e1_train_stage(job, **stage)
    else:
        result = runner.run_e1_eval_stage(job, **stage)
    print(json.dumps(result, allow_nan=False, sort_keys=True, separators=(",", ":")))
    return result


if __name__ == "__main__":
    main()
