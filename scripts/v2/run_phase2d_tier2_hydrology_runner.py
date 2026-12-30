"""One externally authorized, offline Scheduleurm role. No acquisition or rehearsal switches."""
import argparse
import json
from pathlib import Path
import sys

if __name__ == "__main__":
    sys.dont_write_bytecode = True
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--role", required=True, choices=("freeze", "eval"))
    for name in ("job-id", "attempt-id", "code-ref", "environment", "inputs-ref", "expected-stage-grant-sha256"):
        parser.add_argument("--" + name, required=True)
    for name in ("journal-path", "inputs-manifest", "out-dir", "stage-dir",
                 "custodian-authority-json", "stage-grant-json"):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument("--prior-journal-sha256", required=True, type=lambda x: None if x == "none" else x)
    parser.add_argument("--recovery-of")
    parser.add_argument("--freeze-manifest", type=Path)
    parser.add_argument("--attestation-json", type=Path)
    parser.add_argument("--acquisition-receipt-json", type=Path)
    args = vars(parser.parse_args(argv))
    stage_dir = args.pop("stage_dir")
    files = {k: args.pop(k) for k in ("freeze_manifest", "attestation_json", "acquisition_receipt_json")}
    evaluation = args["role"] == "eval"
    if any(bool(v) != evaluation for v in files.values()):
        parser.error("--freeze-manifest, --attestation-json and --acquisition-receipt-json are required only for eval")
    from sensingcompress.v2 import phase2d_tier2_hydrology_runner as runner
    from sensingcompress.v2.phase2d_tier2_hydrology_custody import Tier2Dispatch

    job = Tier2Dispatch(**args)
    if evaluation:
        result = runner.run_eval_stage(job, stage_dir=stage_dir, **files)
    else:
        result = runner.run_freeze_stage(job, stage_dir=stage_dir)
    print(json.dumps(result, allow_nan=False))
    return result


if __name__ == "__main__":
    main()
