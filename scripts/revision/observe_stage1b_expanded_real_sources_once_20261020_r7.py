"""First fixed metadata inventory of the six larger real-network source views."""
import csv
import json
import os
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from observe_stage1_confirmed_19391_19395_scheduler_key_once_20261015 import KeyObservationSession, PASSWORD_ENVIRONMENTS
import dispatch_stage1_v10k_parallel_v3_via_gpu2 as transport

LOCAL = Path(__file__).resolve().parents[2]
BASE = LOCAL / 'logs/stage1b_expanded_real_sources_metadata_20261020_r7'
SOURCE = r'''
import csv,json,os,pathlib,signal,socket
ROOT=pathlib.Path('/home/zhengliang01/scheduleurm_work')
EPA=ROOT/'sensing-compressibility-node007/data/epa/hourly_pm25_2018_2024/series'
EU=ROOT/'sensing-compressibility-webtris/data'

def file_record(path,header=False):
    result=dict(path=str(path),present=path.is_file())
    if not result['present']:return result
    result['bytes']=path.stat().st_size
    if header:
        with path.open('rb') as stream:line=stream.readline(16385)
        if len(line)>16384:raise RuntimeError('fixed metadata header exceeds16KiB')
        result['columns']=next(csv.reader([line.decode('utf-8-sig')]),[])
    return result

def directory_record(path,suffix):
    result=dict(path=str(path),present=path.is_dir(),suffix=suffix)
    if not result['present']:return result
    count=entries=0;examples=[]
    with os.scandir(path) as listing:
        for entry in listing:
            entries+=1
            if entries>20000:raise RuntimeError('fixed nonrecursive source directory exceeds20000 entries')
            if entry.name.endswith(suffix) and entry.is_file():
                count+=1
                examples=sorted(examples+[entry.name])[:4]
    result.update(matching_files=count,example_names=examples)
    return result

def inventory():
    if (socket.gethostname().split('.',1)[0],os.getuid(),os.getgid())!=('zndx',1004,1008):
        raise RuntimeError('fixed expanded-source metadata account differs')
    cases=[]
    for scope in ('west_us_L1','us_L2'):
        prefix=scope+'_2018_2024_gmt'
        cases.append(dict(family='EPA',view=scope,
            metadata=file_record(EPA/(prefix+'_site_metadata.csv'),True),
            original_unimputed_arrays_metadata=file_record(EPA/(prefix+'_site_hourly_arrays.pkl'))))
    for scope in ('west_central_europe_L1','europe_L2'):
        prefix='eea_hourly_pm25_'+scope+'_2018_2024'
        cases.append(dict(family='EEA',view=scope,
            metadata=[file_record(EU/'eea/metadata'/(prefix+'_'+kind+'.csv'),True)
                for kind in ('rawdata_links','series_manifest','download_manifest')],
            unimputed_series_directory=directory_record(EU/'eea/series/pm25_hourly_2018_2024'/scope/'2018_2024','.npz')))
    for scope in ('major_motorways_L1','all_active_L2'):
        cases.append(dict(family='WebTRIS',view=scope,
            raw_report_directory=directory_record(EU/'webtris/raw'/scope/'20240101_20240324','.csv.gz')))
    return dict(state='SIX_LARGER_REAL_NETWORK_SOURCE_METADATA_ONLY',host='zndx',uid=1004,gid=1008,
        source_path_basis='original_producer_conventions_and_recorded_HPC_roots_not_newly_assumed_mounts',
        cases=cases,capture_complete=True,source_or_training_boundary_accepted=False,
        observational_values_or_fitted_cache_opened=False,arrays_predictions_or_future_opened=False,
        new_hashes=False,filesystem_writes=False,scientific_execution=False)

def main():
    def deadline(signum,frame):raise TimeoutError('fixed metadata request exceeded25s')
    signal.signal(signal.SIGALRM,deadline);signal.alarm(25)
    try:
        body=json.dumps(inventory(),sort_keys=True)
        if len(body.encode())>32768:raise RuntimeError('fixed metadata report exceeds32KiB')
        print(body)
    finally:signal.alarm(0)

if __name__=='__main__':main()
'''


def save(label, value):
    with Path(str(BASE)+'.'+label+'.json').open('x',encoding='utf-8') as stream:
        json.dump(value,stream,sort_keys=True,allow_nan=False);stream.write('\n')


def run():
    save('intent',dict(state='CONSUMED_BEFORE_SESSION',scope='EPA_EEA_WebTRIS_L1_L2_metadata_only',
        cases=6,original_L0_scope_replayed=False,scientific_execution=False))
    keys={name:Path(r'C:\Users\Liang\.ssh\id_ed25519') for name in ('GPU2','GPU1','311linux','HPC')}
    with KeyObservationSession(keys) as session:
        reply=session.login(transport.python_command(SOURCE,environment={'PYTHONDONTWRITEBYTECODE':'1'}),timeout=35)
        save('result',dict(selected_gateway=session.selected_gateway,returncode=reply.returncode,
            stdout=reply.stdout,stderr=reply.stderr))
        if reply.returncode or reply.stderr or len(reply.stdout.encode())>32768:
            raise RuntimeError('expanded-source request incomplete; no replay or later request')
        value=json.loads(reply.stdout)
    if (value.get('state'),value.get('host'),value.get('uid'),value.get('gid'),value.get('capture_complete'))!=(
        'SIX_LARGER_REAL_NETWORK_SOURCE_METADATA_ONLY','zndx',1004,1008,True):
        raise RuntimeError('expanded-source metadata identity differs')
    if [(r['family'],r['view']) for r in value['cases']]!=[
        ('EPA','west_us_L1'),('EPA','us_L2'),('EEA','west_central_europe_L1'),('EEA','europe_L2'),
        ('WebTRIS','major_motorways_L1'),('WebTRIS','all_active_L2')]:
        raise RuntimeError('fixed six source coordinates differ')
    save('report',value)
    return value


def main(argv=None):
    code=2
    try:
        if (sys.argv[1:] if argv is None else argv)!=['--execute'] or Path.cwd().resolve()!=LOCAL.resolve():
            raise RuntimeError('canonical workspace and explicit new scope required')
        report=run();code=0
    except Exception as exc:
        report=dict(state='HOLD_EXPANDED_SOURCE_METADATA_NO_REPLAY',error_type=type(exc).__name__,error=str(exc))
    finally:
        for name in PASSWORD_ENVIRONMENTS:os.environ.pop(name,None)
    save('disposition',report)
    print(json.dumps(report,sort_keys=True));return code


if __name__=='__main__':raise SystemExit(main())
