"""New full-account source delta only; no Session, admission, or actual entry."""
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
import prepare_stage1_v10k_seq17_direct_half1_20261015 as recorded

ACCOUNT_STDOUT_LIMIT=524288
REMOVED_LIMIT="        if len(report['processes'])>256:raise RuntimeError('own-user process metadata exceeds256 processes')\n"
OLD_SERIALIZER="encoded=json.dumps(report,sort_keys=True)"
COMPACT_SERIALIZER="encoded=json.dumps(report,sort_keys=True,separators=(',',':'))"


def account_source():
    source=recorded.ACCOUNT_BOUND_SOURCE
    if source.count(REMOVED_LIMIT)!=1 or source.count(OLD_SERIALIZER)!=1:
        raise RuntimeError("recorded account-source delta no longer has its exact reviewed two locations")
    return source.replace(REMOVED_LIMIT,"").replace(OLD_SERIALIZER,COMPACT_SERIALIZER)


ACCOUNT_SOURCE=account_source()
