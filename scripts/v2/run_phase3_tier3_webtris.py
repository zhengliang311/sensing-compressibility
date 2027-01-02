"""Tier 3 WebTRIS release. Run each role in a separate process.

Freeze accepts Stage 3A panel directories and a frozen Stage 3B suite. Only
a complete freeze is releasable. The external JSON binds the spec, receipt,
DEV split digests, both review digests and UTC issue time. The freeze receipt
is under tier3a_freeze/ in the release directory shared by the three roles.
"""
import argparse
import json
from pathlib import Path
import sys

if __name__ == "__main__":
    sys.dont_write_bytecode = True
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from sensingcompress.v2 import phase3_tier3_webtris_custody as custody


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    roles = parser.add_subparsers(required=True)
    for action in (custody.freeze, custody.acquire, custody.score):
        role = roles.add_parser(action.__name__, allow_abbrev=False)
        role.set_defaults(action=action)
        role.add_argument("--out-dir", required=True, type=Path, help="Dedicated release directory")
        if action is custody.freeze:
            role.add_argument("--dev-root", required=True, type=Path)
            role.add_argument("--d4-epochs", type=int,
                              help="Shorter run for synthetic training fixtures only (default 80)")
            role.add_argument("--stage3b-predictions-json", type=Path,
                              help="Pinned Stage 3B suite. Omit for a non-releasable DEV freeze.")
        else:
            role.add_argument("--release-authorization-json", required=True, type=Path)
    args = vars(parser.parse_args(argv))
    action = args.pop("action")
    return action(**args)


if __name__ == "__main__":
    print(json.dumps(main(), sort_keys=True))
