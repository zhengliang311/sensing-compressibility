"""Single-module source edit for the observed explicit RAM down-calibration."""

RELATIVE_PATH = "scheduler_resource/estimates.py"
BEFORE = '''    if observed_mb <= 0:
        return False
    if explicit and deps.maybe_lower_explicit_resource_estimate(
'''
AFTER = '''    if observed_mb <= 0:
        return False
    # An explicit host-RAM budget is a placement floor, not a prior to shrink
    # from another phase's smaller footprint. Larger observations may raise it.
    if key == "ram_mb" and explicit and with_resource_slack(observed_mb, min_mb=min_mb) < cur:
        return False
    if explicit and deps.maybe_lower_explicit_resource_estimate(
'''


def patched_source(source: str) -> str:
    if source.count(BEFORE) != 1:
        raise ValueError("Installed RAM refresh source changed")
    return source.replace(BEFORE, AFTER)
