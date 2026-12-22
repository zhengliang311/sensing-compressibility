"""Observe one fixed report's column/date strings, never its volume values."""
import json
import os
from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from observe_stage1_confirmed_19391_19395_scheduler_key_once_20261015 import KeyObservationSession, PASSWORD_ENVIRONMENTS
import dispatch_stage1_v10k_parallel_v3_via_gpu2 as transport

ROOT = Path(__file__).resolve().parents[2]
BASE = ROOT / 'logs/stage1b_webtris_date_metadata_20261017_r1'
REMOTE = '/home/zhengliang01/scheduleurm_work/sensing-compressibility-stage2-formal-20260912-r2/data/stage1b_webtris_m25_raw_20261017_r1/'
SOURCE = r'''
import csv,gzip,json,os,pathlib,socket,sys
if (socket.gethostname().split('.',1)[0],os.getuid(),os.getgid())!=('zndx',1004,1008):raise RuntimeError('metadata host/account differs')
path=pathlib.Path(sys.argv[1]);dates=[];intervals=[];sites=[];scanned=0
with gzip.open(path,'rt',encoding='utf-8-sig',newline='') as stream:
    reader=csv.DictReader(stream);fields=reader.fieldnames
    for row in reader:
        scanned+=1
        for key,items,limit in (('Report Date',dates,20),('Time Interval',intervals,4),('site_id',sites,2)):
            text=row.get(key,'')
            if text not in items and len(items)<limit:items.append(text)
        if len(dates)>=20 or scanned>=4096:break
print(json.dumps(dict(state='WEBTRIS_ONE_REPORT_DATE_METADATA_ONLY',path=str(path),fields=fields,
    observed_date_strings=dates,observed_interval_strings=intervals,observed_site_ids=sites,
    mechanically_scanned_rows=scanned,volume_cells_selected_or_numerically_parsed=False,
    source_files_modified=False),sort_keys=True))
'''


def save(label, value):
    with Path(str(BASE) + '.' + label + '.json').open('x', encoding='utf-8') as stream:
        json.dump(value, stream, sort_keys=True)
        stream.write('\n')


def main():
    report, code = dict(state='NEW_WEBTRIS_DATE_METADATA_PENDING'), 2
    try:
        if Path.cwd().resolve() != ROOT.resolve():raise RuntimeError('canonical cwd required')
        transfer=json.loads((ROOT/'logs/stage1b_webtris_source_stream_upload_20261017_r1.intent.json').read_text())
        names=[r['relative_path'] for r in transfer['files'] if re.fullmatch(r'raw/20240101_20240324/site_[0-9]+_20240101_20240324\.csv\.gz',r['relative_path'])]
        if len(names)!=988:raise RuntimeError('accepted original report scope differs')
        path=REMOTE+names[0]
        save('intent',dict(state='CONSUMED_BEFORE_SESSION',fixed_path=path,maximum_rows=4096,volume_values=False))
        keys={name:Path(r'C:\Users\Liang\.ssh\id_ed25519') for name in ('GPU2','GPU1','311linux','HPC')}
        with KeyObservationSession(keys) as connection:
            reply=connection.login(transport.python_command(SOURCE,path,environment={'PYTHONDONTWRITEBYTECODE':'1'}),timeout=45)
            save('result',dict(selected_gateway=connection.selected_gateway,stdout=reply.stdout,stderr=reply.stderr,returncode=reply.returncode))
            if reply.returncode or reply.stderr or len(reply.stdout.encode())>16384:raise RuntimeError('metadata capture incomplete; stop all later remote action')
            value=json.loads(reply.stdout)
            if value.get('path')!=path or value.get('volume_cells_selected_or_numerically_parsed') is not False:raise RuntimeError('new date-only scope differs')
            report.update(state='NEW_WEBTRIS_DATE_METADATA_OBSERVED_ONLY',selected_gateway=connection.selected_gateway,
                          fixed_path=path,volume_values_read=False)
        code=0
    except Exception as exc:
        report.update(state='HOLD_NO_LATER_REMOTE_ACTION_OR_REPLAY',error_type=type(exc).__name__,error=str(exc))
    finally:
        for name in PASSWORD_ENVIRONMENTS:os.environ.pop(name,None)
    save('disposition',report)
    print(json.dumps(report,sort_keys=True))
    return code


if __name__=='__main__':sys.exit(main())
