"""One ordinary-user SSH stdin tar upload of the fixed existing WebTRIS files.

Default mode only lists source names/sizes. --execute consumes one new intent;
no SFTP, local full archive, remote overwrite, recovery or automatic retry exists.
"""
from __future__ import annotations

import argparse
import hashlib
import io
import json
import os
from pathlib import Path
import sys
import tarfile
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
from observe_stage1_confirmed_19391_19395_scheduler_key_once_20261015 import KeyObservationSession, PASSWORD_ENVIRONMENTS
import dispatch_stage1_v10k_parallel_v3_via_gpu2 as transport

LOCAL = Path(__file__).resolve().parents[2]
BASE = LOCAL / "logs/stage1b_webtris_source_stream_upload_20261017_r1"
DESTINATION = "/home/zhengliang01/scheduleurm_work/sensing-compressibility-stage2-formal-20260912-r2/data/stage1b_webtris_m25_raw_20261017_r1"
SCHEMA = "stage1b_webtris_existing_source_stream_transfer_20261017_r1"
EXPECTED_FILES = 989
EXPECTED_BYTES = 84804587
MAX_OUTPUT = 65536

RECEIVER_SOURCE = r'''
import hashlib,json,os,pathlib,re,signal,socket,sys,tarfile
SCHEMA='stage1b_webtris_existing_source_stream_transfer_20261017_r1'
DESTINATION='/home/zhengliang01/scheduleurm_work/sensing-compressibility-stage2-formal-20260912-r2/data/stage1b_webtris_m25_raw_20261017_r1'
MANIFEST_LIMIT=262144

def canonical(value):
    return json.dumps(value,sort_keys=True,separators=(',',':'),allow_nan=False).encode('utf-8')

def read_metadata(archive,member,name):
    if member is None or member.name!=name or not member.isfile() or not 0<member.size<=MANIFEST_LIMIT:
        raise RuntimeError('fixed tar manifest member differs')
    with archive.extractfile(member) as stream:
        raw=stream.read(MANIFEST_LIMIT+1)
    if len(raw)!=member.size:raise RuntimeError('tar manifest byte count differs')
    return json.loads(raw)

def receive_archive(input_stream,target,expected_files,expected_bytes,output):
    # The production caller fixes target/counts; tests use tiny synthetic files.
    target.mkdir(exist_ok=False)
    output.write(json.dumps(dict(state='READY_NEW_EXCLUSIVE_WEBTRIS_STREAM',target=str(target),
        expected_files=expected_files,expected_bytes=expected_bytes),sort_keys=True)+'\n');output.flush()
    observed=[]
    with tarfile.open(fileobj=input_stream,mode='r|') as archive:
        scope=read_metadata(archive,archive.next(),'transfer_scope.json')
        records=scope.get('files',[])
        names=[record['relative_path'] for record in records]
        if (scope.get('schema')!=SCHEMA or len(records)!=expected_files or len(set(names))!=len(names)
                or sum(record['bytes'] for record in records)!=expected_bytes
                or names!=sorted(names) or names.count('webtris_sites.csv')!=1):
            raise RuntimeError('fixed WebTRIS source scope differs')
        for record in records:
            name=record['relative_path']
            if (name!='webtris_sites.csv' and re.fullmatch(r'raw/20240101_20240324/site_[0-9]+_20240101_20240324\.csv\.gz',name) is None):
                raise RuntimeError('tar name is outside the fixed source layout')
            if type(record['bytes']) is not int or record['bytes']<0:raise RuntimeError('source byte count differs')
        with (target/'transfer_scope.json').open('xb') as stream:stream.write(canonical(scope))
        for record in records:
            member=archive.next()
            if member is None or member.name!=record['relative_path'] or not member.isfile() or member.size!=record['bytes']:
                raise RuntimeError('tar payload name/order/size differs from fixed source scope')
            destination=target/member.name;destination.parent.mkdir(parents=True,exist_ok=True)
            written=0
            with archive.extractfile(member) as source,destination.open('xb') as target_file:
                while True:
                    block=source.read(1024*1024)
                    if not block:break
                    target_file.write(block);written+=len(block)
            if written!=record['bytes']:raise RuntimeError('new destination byte count differs')
            # One read of the newly written destination substitutes for an80MB
            # network download; no previously accepted asset is rehashed.
            digest=hashlib.sha256();readback=0
            with destination.open('rb') as stream:
                while True:
                    block=stream.read(1024*1024)
                    if not block:break
                    digest.update(block);readback+=len(block)
            if readback!=written:raise RuntimeError('new destination readback size differs')
            observed.append(dict(relative_path=member.name,bytes=written,sha256=digest.hexdigest()))
        expected=read_metadata(archive,archive.next(),'transfer_digests.json')
        if expected.get('schema')!=SCHEMA or expected.get('files')!=observed:
            raise RuntimeError('new destination digests differ from the bytes sent')
        if archive.next() is not None:raise RuntimeError('unexpected extra tar member')
    # Wait for sender EOF before publishing, so padding/flush cannot be left
    # pending while the receiver exits and closes the single channel early.
    trailing=0
    while True:
        block=input_stream.read(16384)
        if not block:break
        trailing+=len(block)
        if trailing>10240:raise RuntimeError('unexpected tar trailing byte count')
    with (target/'file_manifest.json').open('xb') as stream:
        stream.write(canonical(dict(schema=SCHEMA,files=observed)))
    result=dict(schema=SCHEMA,state='WEBTRIS_EXISTING_SOURCE_TRANSFER_COMPLETE',target=str(target),
        file_count=len(observed),payload_bytes=sum(record['bytes'] for record in observed),
        destination_readback_digests_match=True,file_manifest='file_manifest.json',
        complete_published_last=True,scientific_execution=False,payload_semantics_decoded=False)
    with (target/'complete.json').open('xb') as stream:stream.write(canonical(result))
    output.write(json.dumps(result,sort_keys=True)+'\n');output.flush()
    return result

if __name__=='__main__':
    if (socket.gethostname().split('.',1)[0],os.getuid(),os.getgid())!=('zndx',1004,1008):
        raise RuntimeError('ordinary HPC login host/account differs')
    def deadline(_signal,_frame):raise TimeoutError('single WebTRIS stream exceeded900seconds')
    signal.signal(signal.SIGALRM,deadline);signal.alarm(900)
    try:receive_archive(sys.stdin.buffer,pathlib.Path(DESTINATION),989,84804587,sys.stdout)
    finally:signal.alarm(0)
'''


class UploadHold(RuntimeError):
    pass


def canonical(value: Any) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("utf-8")


def inventory(repository: Path = LOCAL) -> list[dict]:
    metadata = repository / "data/webtris/webtris_sites.csv"
    source = repository / "data/webtris/raw/m25_L0/20240101_20240324"
    records = [dict(source_relative="data/webtris/webtris_sites.csv", relative_path="webtris_sites.csv", bytes=metadata.stat().st_size)]
    for path in sorted(source.glob("*.csv.gz"), key=lambda item: item.name):
        records.append(dict(source_relative=path.relative_to(repository).as_posix(),
            relative_path="raw/20240101_20240324/" + path.name, bytes=path.stat().st_size))
    records.sort(key=lambda record: record["relative_path"])
    if len(records) != EXPECTED_FILES or sum(record["bytes"] for record in records) != EXPECTED_BYTES:
        raise UploadHold("fixed existing source count/bytes changed; no Session or payload read")
    return records


class DigestReader:
    def __init__(self, stream):
        self.stream = stream
        self.digest = hashlib.sha256()
        self.byte_count = 0

    def read(self, size: int) -> bytes:
        value = self.stream.read(size)
        self.digest.update(value)
        self.byte_count += len(value)
        return value


def add_bytes(archive, name: str, body: bytes) -> None:
    member = tarfile.TarInfo(name)
    member.size = len(body)
    member.mode = 0o644
    archive.addfile(member, io.BytesIO(body))


def write_archive(output, records: list[dict], *, repository: Path = LOCAL) -> dict:
    """Read each source once directly into tar; never create a local archive."""
    scope = dict(schema=SCHEMA, files=[dict(relative_path=row["relative_path"], bytes=row["bytes"]) for row in records])
    digests = []
    with tarfile.open(fileobj=output, mode="w|", format=tarfile.USTAR_FORMAT) as archive:
        add_bytes(archive, "transfer_scope.json", canonical(scope))
        for row in records:
            path = repository / row["source_relative"]
            if path.stat().st_size != row["bytes"]:
                raise UploadHold("source size changed after fixed inventory; preserve partial transfer")
            member = tarfile.TarInfo(row["relative_path"])
            member.size, member.mode = row["bytes"], 0o644
            with path.open("rb") as source:
                reader = DigestReader(source)
                archive.addfile(member, reader)
            if reader.byte_count != row["bytes"]:
                raise UploadHold("source read did not match the fixed byte count")
            digests.append(dict(relative_path=row["relative_path"], bytes=reader.byte_count, sha256=reader.digest.hexdigest()))
        add_bytes(archive, "transfer_digests.json", canonical(dict(schema=SCHEMA, files=digests)))
    return dict(files_sent=len(digests), payload_bytes_sent=sum(row["bytes"] for row in digests))


def save(label: str, value: Any) -> None:
    with Path(str(BASE) + "." + label + ".json").open("x", encoding="utf-8") as stream:
        json.dump(value, stream, sort_keys=True)
        stream.write("\n")


def finish_result(stdout, stderr, ready: str) -> transport.Result:
    out = ready + transport.channel_text(stdout.read(MAX_OUTPUT + 1), "WebTRIS SSH stdout")
    err = transport.channel_text(stderr.read(MAX_OUTPUT + 1), "WebTRIS SSH stderr")
    result = transport.Result(out, err, stdout.channel.recv_exit_status())
    save("result", dict(stdout=result.stdout, stderr=result.stderr, returncode=result.returncode))
    if len(out.encode()) > MAX_OUTPUT or len(err.encode()) > MAX_OUTPUT:
        raise UploadHold("single upload output exceeded its bound; no further remote action")
    return result


def upload_one_session(connection, records: list[dict]) -> dict:
    """One existing authenticated login exec channel, no helper/API or SFTP probe."""
    command = transport.python_command(RECEIVER_SOURCE, environment={"PYTHONDONTWRITEBYTECODE": "1"})
    stdin, stdout, stderr = connection.hpc.exec_command(command, timeout=60)
    try:
        raw_ready = transport.channel_text(stdout.readline(MAX_OUTPUT + 1), "WebTRIS SSH READY")
        save("ready_result", dict(selected_gateway=connection.selected_gateway, stdout=raw_ready))
        try:
            if len(raw_ready.encode()) > MAX_OUTPUT:
                raise UploadHold("READY output exceeds fixed bound")
            ready = json.loads(raw_ready)
        except (ValueError, UploadHold):
            stdin.close()
            finish_result(stdout, stderr, raw_ready)
            raise UploadHold("new-target READY absent or invalid; no payload sent") from None
        if (ready.get("state"), ready.get("target"), ready.get("expected_files"), ready.get("expected_bytes")) != (
                "READY_NEW_EXCLUSIVE_WEBTRIS_STREAM", DESTINATION, EXPECTED_FILES, EXPECTED_BYTES):
            stdin.close()
            finish_result(stdout, stderr, raw_ready)
            raise UploadHold("new-target READY differs; do not send payload")
        sent = write_archive(stdin, records)
        stdin.flush()
        stdin.close()  # Existing Paramiko ChannelStdinFile sends shutdown_write.
        result = finish_result(stdout, stderr, raw_ready)
        if result.returncode or result.stderr:
            raise UploadHold("single upload did not complete; preserve partial destination and never replay")
        lines = result.stdout.splitlines()
        if len(lines) != 2:
            raise UploadHold("single upload final capture differs")
        completed = json.loads(lines[1])
        if (completed.get("state"), completed.get("file_count"), completed.get("payload_bytes"),
                completed.get("destination_readback_digests_match"), completed.get("complete_published_last")) != (
                "WEBTRIS_EXISTING_SOURCE_TRANSFER_COMPLETE", EXPECTED_FILES, EXPECTED_BYTES, True, True):
            raise UploadHold("single upload final publication differs")
        return dict(state="WEBTRIS_SOURCE_STREAM_TRANSFER_CONFIRMED_ONLY", selected_gateway=connection.selected_gateway,
                    **sent, destination=DESTINATION, local_full_archive_created=False,
                    sftp_used=False, scientific_execution=False)
    finally:
        stdin.close()
        stdout.channel.close()


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--execute", action="store_true")
    args = parser.parse_args(argv)
    report = dict(state="WEBTRIS_SOURCE_STREAM_PREPARATION_ONLY", scientific_execution=False)
    code = 2
    try:
        if Path.cwd().resolve() != LOCAL.resolve():
            raise UploadHold("canonical cwd required")
        records = inventory()
        report.update(file_count=len(records), payload_bytes=sum(row["bytes"] for row in records), destination=DESTINATION)
        if not args.execute:
            print(json.dumps(report, sort_keys=True))
            return 0
        save("intent", dict(state="CONSUMED_BEFORE_SESSION_ONE_STREAM_NO_REPLAY", files=records,
                            destination=DESTINATION, expected_payload_bytes=EXPECTED_BYTES))
        identities = {label: Path(r"C:\Users\Liang\.ssh\id_ed25519") for label in ("GPU2", "GPU1", "311linux", "HPC")}
        with KeyObservationSession(identities) as connection:
            report = upload_one_session(connection, records)
        code = 0
    except Exception as exc:
        report.update(state="HOLD_WEBTRIS_STREAM_NO_FURTHER_REMOTE_ACTION_OR_REPLAY", error_type=type(exc).__name__, error=str(exc))
    finally:
        for name in PASSWORD_ENVIRONMENTS:
            os.environ.pop(name, None)
    if args.execute:
        save("disposition", report)
    print(json.dumps(report, sort_keys=True))
    return code


if __name__ == "__main__":
    sys.exit(main())
