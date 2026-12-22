"""Sole ordinary-user stdin transfer of three existing TAMU source files."""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import sys
import tarfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
import prepare_stage1_v10k_seq17_direct_half1_20261015 as access
from upload_stage1b_webtris_source_stream_once_20261017 import DigestReader, add_bytes, canonical

LOCAL = Path(__file__).resolve().parents[2]
BASE = LOCAL / "logs/stage1b_tamu_load_source_stream_upload_20261018_r1"
DESTINATION = "/home/zhengliang01/scheduleurm_work/sensing-compressibility-stage2-formal-20260912-r2/data/stage1b_tamu_load_raw_20261018_r1"
SCHEMA = "stage1b_tamu_existing_load_source_transfer_20261018_r1"
OWNER = "stage1b_tamu_load_source_stream_upload_20261018_r1"
EXPECTED = [("Time Series/ACTIVISg2000_load_time_series_MW.csv", 106703681),
            ("branch.csv", 266519), ("bus.csv", 145710)]
EXPECTED_BYTES = 107115910
MAX_OUTPUT = 16384

RECEIVER_SOURCE = r'''
import csv,hashlib,json,os,pathlib,re,signal,socket,sys,tarfile
SCHEMA='stage1b_tamu_existing_load_source_transfer_20261018_r1'
OWNER='stage1b_tamu_load_source_stream_upload_20261018_r1'
DESTINATION='/home/zhengliang01/scheduleurm_work/sensing-compressibility-stage2-formal-20260912-r2/data/stage1b_tamu_load_raw_20261018_r1'
EXPECTED=[('Time Series/ACTIVISg2000_load_time_series_MW.csv',106703681),('branch.csv',266519),('bus.csv',145710)]

def canonical(value):
    return json.dumps(value,sort_keys=True,separators=(',',':'),allow_nan=False).encode('utf-8')

def metadata(archive,member,name):
    if member is None or member.name!=name or not member.isfile() or not 0<member.size<=8192:
        raise RuntimeError('new TAMU tar metadata differs')
    with archive.extractfile(member) as stream:raw=stream.read(8193)
    if len(raw)!=member.size:raise RuntimeError('new TAMU tar metadata byte count differs')
    return json.loads(raw)

def source_header(path):
    def line(stream):
        text=stream.readline(131073)
        if not text or len(text)>131072:raise RuntimeError('TAMU new-copy header/first-row bound exceeded')
        return next(csv.reader([text]))
    with path.open('r',encoding='utf-8-sig',newline='') as stream:
        first=line(stream);labels=line(stream)
        if 'Date' not in labels or 'Time' not in labels:raise RuntimeError('TAMU second-header Date/Time absent')
        pattern=re.compile(r'^Bus\s+(\d+)\s+#(\d+)\s+(MW|MVAR)$')
        matches=[pattern.fullmatch(label) for label in labels]
        keys=[(int(match[1]),int(match[2])) for match in matches if match and match[3]=='MW']
        if not keys or any(match and match[3]!='MW' for match in matches) or len(set(keys))!=len(keys):
            raise RuntimeError('TAMU new-copy contribution keys or MW units differ')
        counts={}
        for bus,load in keys:counts[bus]=counts.get(bus,0)+1
        row=line(stream)
        if len(row)!=len(labels):raise RuntimeError('TAMU new-copy first row/header width differs')
        return dict(first_header_columns=len(first),second_header_columns=len(labels),
            date_index=labels.index('Date'),time_index=labels.index('Time'),metadata_labels=labels[:5],
            MW_contribution_columns=len(keys),distinct_BUS_I=len(counts),duplicate_contribution_keys=0,
            multiple_contribution_bus_count=sum(count>1 for count in counts.values()),
            maximum_contributions_per_bus=max(counts.values()),
            first_calendar_label=dict(Date=row[labels.index('Date')],Time=row[labels.index('Time')]))

def receive_archive(input_stream,target,expected,output):
    target.mkdir(exist_ok=False)
    ownership=dict(schema=SCHEMA,owner=OWNER,target=str(target))
    with (target/'owner.json').open('xb') as stream:stream.write(canonical(ownership))
    total=sum(size for name,size in expected)
    output.write(json.dumps(dict(state='READY_NEW_EXCLUSIVE_TAMU_STREAM',owner=OWNER,target=str(target),
        expected_files=3,expected_bytes=total),sort_keys=True)+'\n');output.flush()
    observed=[]
    with tarfile.open(fileobj=input_stream,mode='r|') as archive:
        scope=metadata(archive,archive.next(),'transfer_scope.json')
        records=[dict(relative_path=name,bytes=size) for name,size in expected]
        if scope!=dict(schema=SCHEMA,owner=OWNER,files=records):raise RuntimeError('fixed TAMU source scope differs')
        with (target/'transfer_scope.json').open('xb') as stream:stream.write(canonical(scope))
        for record in records:
            member=archive.next()
            if member is None or not member.isfile() or (member.name,member.size)!=(record['relative_path'],record['bytes']):
                raise RuntimeError('new TAMU tar payload name/order/size differs')
            path=target/member.name;path.parent.mkdir(parents=True,exist_ok=True)
            written=0
            with archive.extractfile(member) as source,path.open('xb') as destination:
                while True:
                    block=source.read(1024*1024)
                    if not block:break
                    destination.write(block);written+=len(block)
            if written!=record['bytes']:raise RuntimeError('new TAMU destination byte count differs')
            digest=hashlib.sha256();readback=0
            with path.open('rb') as stream:
                while True:
                    block=stream.read(1024*1024)
                    if not block:break
                    digest.update(block);readback+=len(block)
            if readback!=written:raise RuntimeError('new TAMU destination first readback byte count differs')
            observed.append(dict(relative_path=member.name,bytes=written,sha256=digest.hexdigest()))
        digests=metadata(archive,archive.next(),'transfer_digests.json')
        if digests!=dict(schema=SCHEMA,owner=OWNER,files=observed):
            raise RuntimeError('new TAMU first-copy digests differ from sent bytes')
        if archive.next() is not None:raise RuntimeError('extra TAMU tar member')
    trailing=0
    while True:
        block=input_stream.read(16384)
        if not block:break
        trailing+=len(block)
        if trailing>10240:raise RuntimeError('unexpected TAMU tar trailing bytes')
    header=source_header(target/expected[0][0])
    with (target/'file_manifest.json').open('xb') as stream:
        stream.write(canonical(dict(schema=SCHEMA,owner=OWNER,files=observed)))
    result=dict(schema=SCHEMA,state='TAMU_EXISTING_LOAD_SOURCE_TRANSFER_COMPLETE',owner=OWNER,target=str(target),
        file_count=3,payload_bytes=sum(row['bytes'] for row in observed),destination_readback_digests_match=True,
        file_manifest='file_manifest.json',complete_published_last=True,load_header=header,
        payload_fields_numerically_parsed=False,first_data_other_cells_mechanically_tokenized_not_numerically_parsed=True,
        full_year_scanned=False,training_missingness_observed=False,calendar_continuity_observed=False,
        old_source_paths_modified=False,scientific_execution=False)
    with (target/'complete.json').open('xb') as stream:stream.write(canonical(result))
    output.write(json.dumps(result,sort_keys=True)+'\n');output.flush()
    return result

if __name__=='__main__':
    if (socket.gethostname(),os.getuid(),os.getgid())!=('zndx',1004,1008):
        raise RuntimeError('TAMU new-copy login host/account differs')
    def deadline(_signal,_frame):raise TimeoutError('single TAMU stream exceeded900seconds')
    signal.signal(signal.SIGALRM,deadline);signal.alarm(900)
    try:receive_archive(sys.stdin.buffer,pathlib.Path(DESTINATION),EXPECTED,sys.stdout)
    finally:signal.alarm(0)
'''


def inventory(repository=LOCAL):
    records = [dict(source_relative="data/tamu/" + name, relative_path=name, bytes=size) for name, size in EXPECTED]
    if any(not (repository / row["source_relative"]).is_file()
           or (repository / row["source_relative"]).stat().st_size != row["bytes"] for row in records):
        raise RuntimeError("original TAMU files absent or sizes changed; no Session or payload read")
    return records


def write_archive(output, records, repository=LOCAL):
    digests = []
    with tarfile.open(fileobj=output, mode="w|", format=tarfile.USTAR_FORMAT) as archive:
        add_bytes(archive, "transfer_scope.json", canonical(dict(schema=SCHEMA, owner=OWNER,
            files=[dict(relative_path=row["relative_path"], bytes=row["bytes"]) for row in records])))
        for row in records:
            path = repository / row["source_relative"]
            if path.stat().st_size != row["bytes"]:
                raise RuntimeError("original TAMU size changed after inventory; preserve partial transfer")
            member = tarfile.TarInfo(row["relative_path"])
            member.size, member.mode = row["bytes"], 0o644
            with path.open("rb") as stream:
                reader = DigestReader(stream)
                archive.addfile(member, reader)
            if reader.byte_count != row["bytes"]:
                raise RuntimeError("original TAMU read byte count differs")
            digests.append(dict(relative_path=row["relative_path"], bytes=reader.byte_count, sha256=reader.digest.hexdigest()))
        add_bytes(archive, "transfer_digests.json", canonical(dict(schema=SCHEMA, owner=OWNER, files=digests)))
    return dict(files_sent=3, payload_bytes_sent=sum(row["bytes"] for row in digests))


def save(label, value):
    with Path(str(BASE) + "." + label + ".json").open("x", encoding="utf-8") as stream:
        json.dump(value, stream, sort_keys=True)
        stream.write("\n")


def finish_result(stdout, stderr, ready, gateway):
    result = access.transport.Result(ready + access.transport.channel_text(stdout.read(MAX_OUTPUT + 1), "TAMU SSH stdout"),
        access.transport.channel_text(stderr.read(MAX_OUTPUT + 1), "TAMU SSH stderr"), stdout.channel.recv_exit_status())
    save("result", dict(selected_gateway=gateway, stdout=result.stdout, stderr=result.stderr, returncode=result.returncode))
    if len(result.stdout.encode()) > MAX_OUTPUT or len(result.stderr.encode()) > MAX_OUTPUT:
        raise RuntimeError("TAMU transfer output bound exceeded; stop without later remote action")
    return result


def upload_one_session(session, records):
    command = access.transport.python_command(RECEIVER_SOURCE, environment={"PYTHONDONTWRITEBYTECODE": "1"})
    stdin, stdout, stderr = session.hpc.exec_command(command, timeout=60)
    try:
        ready_raw = access.transport.channel_text(stdout.readline(MAX_OUTPUT + 1), "TAMU SSH READY")
        save("ready_result", dict(selected_gateway=session.selected_gateway, stdout=ready_raw))
        try:
            if len(ready_raw.encode()) > MAX_OUTPUT:
                raise ValueError("new-target READY output bound exceeded")
            ready = json.loads(ready_raw)
            if (ready.get("state"), ready.get("owner"), ready.get("target"), ready.get("expected_files"), ready.get("expected_bytes")) != (
                    "READY_NEW_EXCLUSIVE_TAMU_STREAM", OWNER, DESTINATION, 3, EXPECTED_BYTES):
                raise ValueError("new-target READY identity differs")
        except ValueError:
            stdin.close()
            finish_result(stdout, stderr, ready_raw, session.selected_gateway)
            raise RuntimeError("new TAMU READY absent/invalid; no payload sent") from None
        try:
            sent = write_archive(stdin, records)
            stdin.flush()
            stdin.close()
        except Exception as exc:
            save("partial_result", dict(selected_gateway=session.selected_gateway, stdout=ready_raw,
                returncode=None, error_type=type(exc).__name__, error=str(exc), transfer_uncertain=True))
            raise
        result = finish_result(stdout, stderr, ready_raw, session.selected_gateway)
        if result.returncode or result.stderr:
            raise RuntimeError("new TAMU transfer failed; preserve destination without replay")
        lines = result.stdout.splitlines()
        if len(lines) != 2:
            raise RuntimeError("new TAMU transfer final capture incomplete")
        complete = json.loads(lines[1])
        expected = dict(schema=SCHEMA, state="TAMU_EXISTING_LOAD_SOURCE_TRANSFER_COMPLETE", owner=OWNER,
            target=DESTINATION, file_count=3, payload_bytes=EXPECTED_BYTES, destination_readback_digests_match=True,
            complete_published_last=True, payload_fields_numerically_parsed=False, full_year_scanned=False,
            training_missingness_observed=False, calendar_continuity_observed=False,
            old_source_paths_modified=False, scientific_execution=False)
        if any(complete.get(key) != value for key, value in expected.items()) or not complete.get("load_header"):
            raise RuntimeError("new TAMU source publication identity/completeness differs")
        return dict(state="TAMU_EXISTING_SOURCE_STREAM_TRANSFER_AND_HEADER_CONFIRMED_ONLY",
            selected_gateway=session.selected_gateway, destination=DESTINATION, owner=OWNER, **sent,
            publication=complete, local_full_archive_created=False, sftp_used=False, scientific_execution=False)
    finally:
        stdin.close()
        stdout.channel.close()


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--execute", action="store_true")
    args = parser.parse_args(argv)
    code = 2
    try:
        if Path.cwd().resolve() != LOCAL.resolve():
            raise RuntimeError("canonical project cwd required")
        records = inventory()
        if not args.execute:
            print(json.dumps(dict(state="LOCAL_TAMU_SOURCE_STREAM_PREPARATION_ONLY", destination=DESTINATION,
                owner=OWNER, files=records, payload_bytes=EXPECTED_BYTES, remote_requests=0), sort_keys=True))
            return 0
        save("intent", dict(state="NEW_TAMU_SOURCE_STREAM_CONSUMED_BEFORE_SESSION_NO_REPLAY", owner=OWNER,
            destination=DESTINATION, files=records, expected_payload_bytes=EXPECTED_BYTES))
        keys = {name: Path(r"C:\Users\Liang\.ssh\id_ed25519") for name in ("GPU2", "GPU1", "311linux", "HPC")}
        with access.KeyObservationSession(keys) as session:
            report = upload_one_session(session, records)
        code = 0
    except Exception as exc:
        report = dict(state="HOLD_NEW_TAMU_SOURCE_STREAM_NO_LATER_REMOTE_ACTION_OR_REPLAY",
            error_type=type(exc).__name__, error=str(exc), scientific_execution=False)
    finally:
        for name in access.PASSWORD_ENVIRONMENTS:
            os.environ.pop(name, None)
    if args.execute:
        save("disposition", report)
    print(json.dumps(report, sort_keys=True))
    return code


if __name__ == "__main__":
    raise SystemExit(main())
