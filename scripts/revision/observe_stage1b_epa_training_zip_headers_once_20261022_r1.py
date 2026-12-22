"""Fixed training-year EPA ZIP visibility and CSV headers, never observation rows."""
import json
import os
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import prepare_stage1_v10k_seq17_direct_half1_20261015 as access

LOCAL = Path(__file__).resolve().parents[2]
BASE = LOCAL / "logs/stage1b_epa_training_zip_headers_20261022_r1"
SOURCE = r'''
import csv,io,json,os,pathlib,socket,zipfile
if (socket.gethostname().split('.',1)[0],os.getuid(),os.getgid())!=('zndx',1004,1008):raise RuntimeError('EPA training source account differs')
root=pathlib.Path('/home/zhengliang01/scheduleurm_work/sensing-compressibility-node007/data/epa/hourly_pm25_2018_2024/raw')
records=[]
for parameter in ('88101','88502'):
    for year in (2018,2019,2020,2021):
        path=root/('hourly_'+parameter+'_'+str(year)+'.zip')
        present=path.is_file()
        row=dict(parameter=parameter,year=year,path=str(path),present=present,bytes=path.stat().st_size if present else None)
        if present:
            with zipfile.ZipFile(path) as archive:
                member=next((name for name in archive.namelist() if name.lower().endswith('.csv')),None)
                if member is None:raise RuntimeError('producer-selected first CSV absent: '+str(path))
                with archive.open(member) as stream:header=stream.readline(16385)
            if not header or len(header)>16384 or not header.endswith(b'\n'):raise RuntimeError('EPA first CSV header incomplete/oversized')
            row.update(first_csv_member=member,header_columns=next(csv.reader(io.StringIO(header.decode('utf-8-sig')))),header_bytes=len(header))
        records.append(row)
report=dict(state='EPA_FIXED_TRAINING_ZIP_HEADER_METADATA_ONLY',host='zndx',uid=1004,gid=1008,
    files=records,all_eight_present=all(row['present'] for row in records),
    source_contract='scripts/revision/epa_pm25_hourly_cache.py:145-150,261-268',
    observation_rows_read=False,future_or_validation_year_opened=False,archive_extracted_or_downloaded=False,
    source_modified=False,training_source_accepted=False,scientific_execution=False)
encoded=json.dumps(report,sort_keys=True,allow_nan=False)
if len(encoded.encode())>32768:raise RuntimeError('EPA fixed eight ZIP header metadata exceeds32KiB')
print(encoded)
'''


def save(label, value):
    with Path(str(BASE) + "." + label + ".json").open("x", encoding="utf-8") as stream:
        json.dump(value, stream, sort_keys=True, allow_nan=False); stream.write("\n")


def observe():
    save("intent", dict(state="FIXED_EIGHT_TRAINING_ZIP_HEADER_SCOPE_CONSUMED_BEFORE_SESSION",
        parameters=["88101", "88502"], years=[2018, 2019, 2020, 2021], observations=False))
    keys = {name: Path(r"C:\Users\Liang\.ssh\id_ed25519") for name in ("GPU2", "GPU1", "311linux", "HPC")}
    with access.KeyObservationSession(keys) as session:
        reply = session.login(access.transport.python_command(SOURCE,
            environment={"PYTHONDONTWRITEBYTECODE": "1"}), timeout=60)
        save("result", dict(selected_gateway=session.selected_gateway, returncode=reply.returncode, stdout=reply.stdout, stderr=reply.stderr))
        if reply.returncode or reply.stderr or len(reply.stdout.encode()) > 32768:
            raise RuntimeError("EPA selected metadata request incomplete; no later request/replay")
        report = json.loads(reply.stdout)
    expected = [(parameter, year) for parameter in ("88101", "88502") for year in (2018, 2019, 2020, 2021)]
    if ((report.get("state"), report.get("host"), report.get("uid"), report.get("gid"), report.get("observation_rows_read")) != (
            "EPA_FIXED_TRAINING_ZIP_HEADER_METADATA_ONLY", "zndx", 1004, 1008, False)
            or [(row.get("parameter"), row.get("year")) for row in report.get("files", [])] != expected):
        raise RuntimeError("EPA fixed training source metadata identity differs")
    save("report", report); return report


def main(argv=None):
    code = 2
    try:
        if (sys.argv[1:] if argv is None else argv) != ["--observe"] or Path.cwd().resolve() != LOCAL.resolve():
            raise RuntimeError("canonical cwd and explicit fixed EPA metadata observation required")
        report = observe(); code = 0
    except Exception as exc:
        report = dict(state="HOLD_EPA_HEADER_SCOPE_NO_LATER_REQUEST_OR_REPLAY", error_type=type(exc).__name__, error=str(exc))
    finally:
        for name in access.PASSWORD_ENVIRONMENTS:
            os.environ.pop(name, None)
    save("disposition", report); print(json.dumps(report, sort_keys=True)); return code


if __name__ == "__main__":
    raise SystemExit(main())
