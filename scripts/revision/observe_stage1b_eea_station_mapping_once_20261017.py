"""One new bounded EEA metadata interpretation, not a repeat source inventory."""
import json
import os
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from observe_stage1_confirmed_19391_19395_scheduler_key_once_20261015 import KeyObservationSession, PASSWORD_ENVIRONMENTS
import dispatch_stage1_v10k_parallel_v3_via_gpu2 as transport

ROOT = Path(__file__).resolve().parents[2]
BASE = ROOT / 'logs/stage1b_eea_station_mapping_observation_20261017_r1'
SOURCE = r'''
import ast,collections,csv,json,os,pathlib,socket,struct,zipfile
if (socket.gethostname().split('.',1)[0],os.getuid(),os.getgid())!=('zndx',1004,1008):
    raise RuntimeError('EEA metadata interpretation host/account differs')
root=pathlib.Path('/home/zhengliang01/scheduleurm_work/sensing-compressibility-webtris')
manifest=root/'data/eea/metadata/eea_hourly_pm25_germany_L0_2018_2024_series_manifest.csv'
if manifest.stat().st_size>1048576:raise RuntimeError('fixed EEA metadata exceeds bound')
with manifest.open(encoding='utf-8-sig',newline='') as stream:rows=list(csv.DictReader(stream))
if len(rows)>2000:raise RuntimeError('EEA metadata row bound exceeded')
columns=('AirQualityStationEoICode','AirQualityStation','SamplingPoint','Latitude','Longitude',
         'UnitOfAirpollutionLevel','observationFrequency','series_status','series_path')
if not rows or any(column not in rows[0] for column in columns):
    raise RuntimeError('EEA mapping fields unavailable')
usable=[row for row in rows if row['series_status'] in ('cached','built')]
groups=collections.defaultdict(list);fallbacks=collections.Counter()
for row in usable:
    for field in ('AirQualityStationEoICode','AirQualityStation','SamplingPoint'):
        key=row[field].strip()
        if key and key.lower() not in ('nan','none'):break
    else:raise RuntimeError('EEA physical identity missing')
    fallbacks[field]+=1;groups[key].append(row)
unit_counts=dict(collections.Counter(row['UnitOfAirpollutionLevel'] for row in usable))
frequency_counts=dict(collections.Counter(row['observationFrequency'] for row in usable))
coordinate_conflicts=[];unit_conflicts=[]
for key,group in groups.items():
    coordinates={(row['Latitude'].strip(),row['Longitude'].strip()) for row in group}
    units={row['UnitOfAirpollutionLevel'] for row in group}
    if len(coordinates)>1:coordinate_conflicts.append(key)
    if len(units)>1:unit_conflicts.append(key)
example=root/'data/eea/series/pm25_hourly_2018_2024/germany_L0/2018_2024/SPO.DE_DEBB007_PM2_dataGroup1.npz'
with zipfile.ZipFile(example) as archive:
    names=archive.namelist()
    with archive.open('values.npy') as stream:
        magic=stream.read(8)
        if magic!=b'\x93NUMPY\x01\x00':raise RuntimeError('EEA observed writer header differs')
        size=struct.unpack('<H',stream.read(2))[0]
        if size>4096:raise RuntimeError('EEA fixed value header exceeds bound')
        header=ast.literal_eval(stream.read(size).decode('latin1').strip())
samples=[{key:row[key] for key in columns if key!='series_path'} |
         {'series_filename':pathlib.PurePosixPath(row['series_path']).name} for row in usable[:5]]
print(json.dumps(dict(schema='stage1b_eea_station_mapping_observation_20261017_r1',
    host='zndx',uid=1004,gid=1008,manifest=str(manifest),metadata_rows=len(rows),
    series_status_counts=dict(collections.Counter(row['series_status'] for row in rows)),
    usable_sampling_rows=len(usable),physical_station_count=len(groups),
    station_identity_fallback_counts=dict(fallbacks),unit_counts=unit_counts,
    frequency_counts=frequency_counts,
    sampling_rows_per_station_counts=dict(collections.Counter(len(group) for group in groups.values())),
    coordinate_conflict_count=len(coordinate_conflicts),coordinate_conflict_examples=coordinate_conflicts[:5],
    unit_conflict_count=len(unit_conflicts),unit_conflict_examples=unit_conflicts[:5],
    samples=samples,example_npz_member_names=names,example_values_header=header,
    scientific_array_values_decoded=False,whole_window_completeness_used_for_eligibility=False,
    scientific_execution=False,filesystem_writes=False),sort_keys=True))
'''


def save(label, value):
    with Path(str(BASE) + '.' + label + '.json').open('x', encoding='utf-8') as stream:
        json.dump(value, stream, sort_keys=True)
        stream.write('\n')


def main():
    report = dict(state='EEA_MAPPING_PENDING', scientific_execution=False)
    code = 2
    try:
        if Path.cwd().resolve() != ROOT.resolve():
            raise RuntimeError('canonical cwd required')
        save('intent', dict(state='CONSUMED_BEFORE_SESSION',
             scope='fixed metadata physical-station/unit mapping and one npy header, no values'))
        keys = {label: Path(r'C:\Users\Liang\.ssh\id_ed25519') for label in ('GPU2','GPU1','311linux','HPC')}
        with KeyObservationSession(keys) as connection:
            result = connection.login(transport.python_command(SOURCE,
                environment={'PYTHONDONTWRITEBYTECODE':'1'}), timeout=35)
            save('result', dict(selected_gateway=connection.selected_gateway, stdout=result.stdout,
                               stderr=result.stderr, returncode=result.returncode))
            if result.returncode or result.stderr or len(result.stdout.encode()) > 65536:
                raise RuntimeError('EEA mapping incomplete; stop all further remote action')
            observed = json.loads(result.stdout)
            if (observed.get('host'), observed.get('uid'), observed.get('gid'),
                observed.get('scientific_array_values_decoded')) != ('zndx',1004,1008,False):
                raise RuntimeError('EEA mapping identity or scope differs')
            report.update(state='NEW_EEA_PHYSICAL_MAPPING_METADATA_OBSERVED_ONLY',
                          selected_gateway=connection.selected_gateway, observation=observed)
        code = 0
    except Exception as exc:
        report.update(state='HOLD_EEA_MAPPING_NO_FURTHER_REMOTE_ACTION_OR_REPLAY',
                      error_type=type(exc).__name__, error=str(exc))
    finally:
        for name in PASSWORD_ENVIRONMENTS:
            os.environ.pop(name, None)
    save('disposition', report)
    print(json.dumps({key:report.get(key) for key in ('state','error','scientific_execution')}, sort_keys=True))
    return code


if __name__ == '__main__':
    sys.exit(main())
