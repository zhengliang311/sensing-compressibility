"""Inspect a WebTRIS cache on GPU2 without transferring the large pickle."""

from __future__ import annotations

import argparse
import shlex
import sys

from deploy_stage2_masked_st_transformer_unified_to_hpc import connect_client, env_secret, run


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cache-rel", default="data/path_b_cache_external/webtris_all_active_L2_20240101_20240324.pkl")
    parser.add_argument("--raw-rel", default="data/webtris/raw/all_active_L2/20240101_20240324")
    parser.add_argument("--gateway-host", default="tf290q6n.zjz-service.cn")
    parser.add_argument("--gateway-port", type=int, default=23035)
    parser.add_argument("--gateway-user", default="erzhu419")
    parser.add_argument("--gateway-password-env", default="GPU2_PASSWORD")
    parser.add_argument("--remote-root", default="/home/erzhu419/sensing-compressibility-webtris")
    parser.add_argument("--python-bin", default="/home/erzhu419/resac_envs/resac-jax-535-py310-final/bin/python")
    args = parser.parse_args()

    gpu2_password = env_secret(args.gateway_password_env)
    gateway = connect_client(args.gateway_host, args.gateway_port, args.gateway_user, gpu2_password)
    try:
        cmd = f"""
cd {shlex.quote(args.remote_root)}
{shlex.quote(args.python_bin)} - <<'PY'
import pickle
from pathlib import Path
import numpy as np
p = Path({args.cache_rel!r})
raw = Path({args.raw_rel!r})
print('cache_exists', p.exists(), p.stat().st_size if p.exists() else -1)
print('raw_site_files', len(list(raw.glob('site_*.csv.gz'))) if raw.exists() else -1)
failed = raw / '_failed_sites.csv'
print('failed_file', failed.exists(), failed.stat().st_size if failed.exists() else -1)
if failed.exists():
    print('failed_rows_ex_header', max(0, sum(1 for _ in failed.open(encoding='utf-8')) - 1))
with p.open('rb') as f:
    cache = pickle.load(f)
X = np.asarray(cache.get('X_raw', cache.get('X')))
print('X_shape', X.shape)
print('finite', bool(np.isfinite(X).all()))
dates = cache.get('dates')
print('dates_len', len(dates) if dates is not None else None)
print('dates_first_last', str(dates[0]) if dates is not None and len(dates) else None, str(dates[-1]) if dates is not None and len(dates) else None)
for key in ['scale_id', 'source', 'signal_transform', 'sampling', 'original_unit']:
    print(key, cache.get(key))
meta = cache.get('metadata', {{}}) or {{}}
print('metadata_keys', sorted(meta))
for key in ['N_before_completeness', 'N', 'T', 'min_completeness', 'mi_mode', 'granger_mode', 'mi_candidates']:
    print('metadata.' + key, meta.get(key))
for key in ['W_physical', 'W_corr', 'W_mi', 'W_granger', 'W_temporal']:
    W = cache.get(key)
    if W is None:
        print(key, None)
    else:
        print(key, W.shape, getattr(W, 'nnz', 'dense'))
PY
"""
        print(run(gateway, cmd, timeout=240, check=False), flush=True)
    finally:
        gateway.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
