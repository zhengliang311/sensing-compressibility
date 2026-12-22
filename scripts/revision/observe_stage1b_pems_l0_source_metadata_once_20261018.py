"""One new L0 static-selector observation; reuse the settled L1 raw-source manifest."""
import argparse
import json
import os
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from observe_stage1_confirmed_19391_19395_scheduler_key_once_20261015 import KeyObservationSession, PASSWORD_ENVIRONMENTS
import dispatch_stage1_v10k_parallel_v3_via_gpu2 as transport

LOCAL = Path(__file__).resolve().parents[2]
BASE = LOCAL / "logs/stage1b_pems_l0_source_metadata_20261018_r1"
ROOT = "/home/zhengliang01/scheduleurm_work/sensing-compressibility-stage2-formal-20260912-r2"
SOURCE = r'''
import csv,datetime,io,json,math,os,pathlib,socket
if (socket.gethostname().split('.',1)[0],os.getuid(),os.getgid())!=('zndx',1004,1008):
    raise RuntimeError('new L0 static source host/account differs')
root=pathlib.Path('/home/zhengliang01/scheduleurm_work/sensing-compressibility-stage2-formal-20260912-r2')
manifest_path=root/'data/stage2_pems_l1_raw_boundary_v1/audit_not_for_model_process/source_inventory_manifest.json'
with manifest_path.open('rb') as stream:manifest_bytes=stream.read(65537)
if not 0<len(manifest_bytes)<=65536:raise RuntimeError('original source manifest exceeds fixed small scope')
manifest=json.loads(manifest_bytes)
if manifest.get('schema')!='stage2_pems_l1_raw_boundary_materialization_v1_source_audit' or manifest.get('scale_id')!='pems_d4_all_mainline_L1':
    raise RuntimeError('original L1 source-manifest provenance differs')
records=manifest['full_source_inventory']
expected=[('data/pems/d04_text_meta_2026_04_08.txt','metadata',None)]
for day in range(28):
    date=datetime.date(2026,4,13)+datetime.timedelta(days=day)
    role='training' if day<14 else ('validation' if day<21 else 'future')
    expected.append(('data/pems/d04_text_station_5min_'+date.strftime('%Y_%m_%d')+'.txt.gz',role,str(date)))
if [(record['path'],record['role'],record['date']) for record in records]!=expected:
    raise RuntimeError('new L0 reuse does not reference the original fixed29 source roles/dates')
metadata_path=root/records[0]['path']
with metadata_path.open('rb') as stream:metadata_bytes=stream.read(1048577)
if not 0<len(metadata_bytes)<=1048576:raise RuntimeError('new L0 static metadata exceeds fixed scope')
reader=csv.DictReader(io.StringIO(metadata_bytes.decode('utf-8')),delimiter='\t')
required=('ID','Type','Fwy','District','Dir','Abs_PM','Latitude','Longitude','Lanes')
if not set(required).issubset(reader.fieldnames or []):raise RuntimeError('new L0 static selector columns absent')
selected=[];invalid=[]
def finite_number(value):
    try:result=float(value)
    except (TypeError,ValueError):return None
    return result if math.isfinite(result) else None
for row in reader:
    if row['Type']!='ML' or finite_number(row['Fwy'])!=101:continue
    values={key:finite_number(row[key]) for key in ('ID','District','Abs_PM','Latitude','Longitude','Lanes')}
    detector_id=values['ID']
    if detector_id is None or detector_id!=int(detector_id):raise RuntimeError('new L0 static candidate ID invalid')
    detector_id=int(detector_id);selected.append(detector_id)
    bad=[key for key,value in values.items() if value is None]
    if values['District']!=4:bad.append('District_not4')
    if not row['Dir'].strip():bad.append('Dir')
    if values['Lanes'] is not None and (values['Lanes']<=0 or values['Lanes']!=int(values['Lanes'])):bad.append('Lanes_nonpositive_or_noninteger')
    if bad:invalid.append(dict(detector_id=detector_id,fields=bad))
if not selected or len(set(selected))!=len(selected):raise RuntimeError('new L0 static candidate axis empty or duplicated')
report=dict(state='NEW_PEMS_L0_STATIC_SELECTOR_AND_ORIGINAL_SOURCE_PATHS_ONLY',host='zndx',uid=1004,gid=1008,
 scale_id='pems_d4_us101_L0',year=2026,source_root=str(root),source_manifest=str(manifest_path),metadata_path=str(metadata_path),
 candidate_definition='original_D04_metadata_Type_ML_and_Fwy101',static_candidate_count=len(selected),
 static_candidate_ids=sorted(selected),candidate_metadata_issues=invalid,
 source_paths=[dict(path=str(root/record['path']),role=record['role'],date=record['date'],bytes=record['bytes']) for record in records],
 source_count=29,source_member_stat_or_hash_repeated=False,source_manifest_values_reused_not_reverified=True,
 raw_observation_files_opened=False,validation_or_future_observation_values_read=False,
 scientific_execution=False,training_qualification_or_final_N_inferred=False,compute_capacity_measured=False)
encoded=json.dumps(report,sort_keys=True)
if len(encoded.encode('utf-8'))>65536:raise RuntimeError('new L0 metadata response exceeds64KiB')
print(encoded)
'''


def save(label, value):
    with Path(str(BASE) + "." + label + ".json").open("x", encoding="utf-8") as stream:
        json.dump(value, stream, sort_keys=True, allow_nan=False)
        stream.write("\n")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--execute", action="store_true")
    args = parser.parse_args(argv)
    if not args.execute:
        print(json.dumps(dict(state="LOCAL_NEW_PEMS_L0_SOURCE_METADATA_SCOPE_ONLY", year=2026,
            scale_id="pems_d4_us101_L0", raw_source_count=29, source_member_stat_or_hash_repeated=False,
            raw_observation_files_opened=False, remote_requests=0, scientific_acceptance=False), sort_keys=True))
        return 0
    report, code = dict(state="NEW_PEMS_L0_SOURCE_METADATA_PENDING", scientific_acceptance=False), 2
    try:
        if Path.cwd().resolve() != LOCAL.resolve():
            raise RuntimeError("canonical project cwd required")
        save("intent", dict(state="CONSUMED_BEFORE_SESSION", source_root=ROOT,
            new_scope="Original manifest path reuse and US101 mainline static selector only", observation_values_read=False))
        keys = {name: Path(r"C:\Users\Liang\.ssh\id_ed25519") for name in ("GPU2", "GPU1", "311linux", "HPC")}
        with KeyObservationSession(keys) as session:
            reply = session.login(transport.python_command(SOURCE, environment={"PYTHONDONTWRITEBYTECODE": "1"}), timeout=35)
            save("result", dict(selected_gateway=session.selected_gateway,
                returncode=reply.returncode, stdout=reply.stdout, stderr=reply.stderr))
            if reply.returncode or reply.stderr or len(reply.stdout.encode("utf-8")) > 65536:
                raise RuntimeError("new L0 source metadata capture incomplete; no later remote action or replay")
            observed = json.loads(reply.stdout)
            if ((observed.get("state"),observed.get("host"),observed.get("uid"),observed.get("gid"),observed.get("year"),observed.get("source_count"))!=(
                    "NEW_PEMS_L0_STATIC_SELECTOR_AND_ORIGINAL_SOURCE_PATHS_ONLY","zndx",1004,1008,2026,29)
                    or any(observed.get(key) is not False for key in ('source_member_stat_or_hash_repeated',
                        'raw_observation_files_opened','validation_or_future_observation_values_read','scientific_execution',
                        'training_qualification_or_final_N_inferred','compute_capacity_measured'))):
                raise RuntimeError("new L0 metadata capture identity or scope differs")
            report.update(state="PASS_NEW_L0_STATIC_SOURCE_OBSERVATION_ONLY", observation=observed,
                boundary_dispatch_ready=False, training_qualification_or_final_N_inferred=False)
        code = 0
    except Exception as exc:
        report.update(state="HOLD_NEW_L0_NO_FURTHER_REMOTE_ACTION_OR_REPLAY", error_type=type(exc).__name__,error=str(exc))
    finally:
        for name in PASSWORD_ENVIRONMENTS:
            os.environ.pop(name, None)
    save("disposition", report)
    print(json.dumps(report, sort_keys=True))
    return code


if __name__ == "__main__":
    sys.exit(main())
