"""Locate the three independently ready static-L5 inputs; metadata and small CSV only."""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from observe_stage1_confirmed_19391_19395_scheduler_key_once_20261015 import KeyObservationSession, PASSWORD_ENVIRONMENTS
import dispatch_stage1_v10k_parallel_v3_via_gpu2 as transport

LOCAL = Path(__file__).resolve().parents[2]
BASE = LOCAL / "logs/stage1_l5_missing_sources_observation_20261020_r2"
ROOTS = (
    "/home/zhengliang01/scheduleurm_work/sensing-compressibility-node007",
    "/home/zhengliang01/scheduleurm_work/sensing-compressibility-webtris",
)
TARGETS = {
    "tamu_load_N1125": {
        "cache": "data/path_b_cache_fullscale/tamu_full2016_N1125.pkl",
        "baseline": "figures/revision/stage1_parseval_v2/us_power_load_certified_v2/stage1_us_power_load_parseval_v2_certified_best_summary.csv",
    },
    "tamu_voltage_N2000": {
        "cache": "data/path_b_cache_fullscale/tamu_voltage_full2016_N2000.pkl",
        "baseline": "figures/revision/stage1_parseval_v2/tamu_resolution_20260714/v2k_certified_v2/stage1_tamu_v2k_parseval_v2_certified_best_summary.csv",
    },
    "webtris_all_active_L2": {
        "cache": "data/path_b_cache_external/webtris_all_active_L2_20240101_20240324.pkl",
        "baseline": "figures/revision/stage1_parseval_v2/eu_traffic_l2_certified_v2/stage1_eu_traffic_l2_parseval_v2_certified_best_summary.csv",
    },
}
REMOTE = r'''
import csv,io,json,os,pathlib,socket,sys
if (socket.gethostname().split('.',1)[0],os.getuid(),os.getgid())!=('zndx',1004,1008):
    raise RuntimeError('static L5 source location host/account differs')
roots=json.loads(sys.argv[1]);targets=json.loads(sys.argv[2]);facts=[]
for root in roots:
    for scale,binding in targets.items():
        item=dict(root=root,scale_id=scale,files={})
        for role,relative in binding.items():
            path=pathlib.Path(root)/relative;present=path.is_file()
            rec=dict(path=str(path),exists=present,bytes=path.stat().st_size if present else None)
            if role=='baseline' and present:
                with path.open('rb') as stream:body=stream.read(16385)
                if len(body)>16384:raise RuntimeError('exact accepted L5 baseline summary exceeds16KiB')
                rows=list(csv.DictReader(io.StringIO(body.decode('utf-8-sig'))))
                rec['rows']=[row for row in rows if row['scale_id']==scale]
            item['files'][role]=rec
        facts.append(item)
python=pathlib.Path('/home/zhengliang01/scheduleurm_work/conda_envs/scomp-py310/bin/python')
runtime=dict(python=str(python),executable=python.is_file() and os.access(python,os.X_OK))
for name in ('numpy','scipy','pandas'):
    runtime[name+'_package_file']=(python.parent.parent/('lib/python3.10/site-packages/'+name+'/__init__.py')).is_file()
report=dict(state='THREE_STATIC_L5_SOURCE_LOCATIONS_OBSERVED_ONLY',host='zndx',uid=1004,gid=1008,
    candidates=facts,runtime_files=runtime,arrays_read=False,input_hashes_computed=False,scientific_execution=False)
encoded=json.dumps(report,sort_keys=True,allow_nan=False)
if len(encoded.encode('utf-8'))>40000:raise RuntimeError('L5 metadata reply exceeds40KB')
print(encoded)
'''


def save(label, value):
    with Path(str(BASE) + '.' + label + '.json').open('x', encoding='utf-8') as stream:
        json.dump(value, stream, sort_keys=True, allow_nan=False)
        stream.write('\n')


def run():
    save('intent', dict(state='CONSUMED_BEFORE_SESSION', roots=ROOTS, targets=TARGETS,
        scope='EXACT_THREE_STATIC_L5_CACHE_STATS_AND_SMALL_ACCEPTED_BASELINE_SUMMARIES'))
    keys = {name: Path(r'C:\Users\Liang\.ssh\id_ed25519') for name in ('GPU2','GPU1','311linux','HPC')}
    with KeyObservationSession(keys) as session:
        reply = session.login(transport.python_command(REMOTE, json.dumps(ROOTS), json.dumps(TARGETS),
            environment={'PYTHONDONTWRITEBYTECODE': '1'}), timeout=40)
        save('result', dict(selected_gateway=session.selected_gateway, returncode=reply.returncode,
                           stdout=reply.stdout, stderr=reply.stderr))
        if reply.returncode or reply.stderr:
            raise RuntimeError('selected L5 metadata request incomplete; no subsequent request')
        facts = json.loads(reply.stdout)
        if (facts.get('state'),facts.get('host'),facts.get('uid'),facts.get('gid')) != (
                'THREE_STATIC_L5_SOURCE_LOCATIONS_OBSERVED_ONLY','zndx',1004,1008):
            raise RuntimeError('L5 metadata identity differs')
    save('disposition', facts)
    print(json.dumps(dict(state=facts['state'],candidate_bindings=len(facts['candidates']),scientific_execution=False)))


if __name__ == '__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--observe-once', action='store_true', required=True)
    parser.parse_args()
    code=0
    try:
        run()
    except Exception as exc:
        code=2
        print(json.dumps(dict(state='HELD_NO_LATER_REMOTE_ACTION',error_type=type(exc).__name__,error=str(exc))))
    finally:
        for name in PASSWORD_ENVIRONMENTS:os.environ.pop(name,None)
    raise SystemExit(code)
