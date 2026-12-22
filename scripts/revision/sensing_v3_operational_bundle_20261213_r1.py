"""Build the V3 real-network source delivery after training acceptance. No connection or dispatch."""
import ast
import base64
import json
from pathlib import Path
import zlib

import sensing_v3_fold_worker_20261213_r1 as worker

LOCAL = Path(__file__).resolve().parents[2]
TASKS = dict(epa_88101_L1="t46040", epa_88101_L2="t46041",
             eea_germany_L0="t46042", webtris_m25_L0="t46043")
MODULES = (worker.NAME, "sensing_v3_fold_handoff_20261213_r1",
           "sensing_v3_fold_predict_20261213_r1", "sensing_v3_fold_score_20261213_r1",
           "sensing_v3_response_read_20261213_r1")
NAMES = tuple(m+".py" for m in MODULES) + (worker.PLAN, worker.TRAIN, "operational.training.json")


def pack(packet):
    """Transport only. The caller must first bind actual main and independent acceptance records."""
    bodies = [(LOCAL/"scripts"/"revision"/name).read_bytes() for name in NAMES[:5]]
    for name, body in zip(NAMES, bodies):
        ast.parse(body, filename=name, feature_version=(3, 10))
    bodies.extend((LOCAL/"configs"/name).read_bytes() for name in NAMES[5:7])
    training = json.loads(bodies[6])
    worker.accepted_features(packet, training, "operational", "EPA")
    if {case:row["task_id"] for case, row in packet["cases"].items()} != TASKS:
        raise ValueError("wrong operational extraction identity")
    bodies.append((json.dumps(packet, sort_keys=True, allow_nan=False, separators=(",",":"))+"\n").encode())
    inventory = [dict(name=n, bytes=len(b)) for n, b in zip(NAMES, bodies, strict=True)]
    wire = base64.b64encode(zlib.compress(b"".join(bodies)))
    if len(wire) > 65536:
        raise ValueError("compressed operational input exceeds 64 KiB")
    return wire, inventory


# The later controller supplies only the eight exact byte lengths as its argument.
# No service observations are transferred with the source.
INSTALL = """
import base64, json, os, pathlib, socket, sys, zlib
snapshot = pathlib.Path(%r)
output = pathlib.Path(%r)
names = %r
sizes = json.loads(sys.argv[1])
if (socket.gethostname().split('.',1)[0], os.getuid(), os.getgid()) != ('zndx',1004,1008):
    raise RuntimeError('source host differs')
if snapshot.exists() or output.exists():
    raise RuntimeError('V3 source or output already present')
wire = sys.stdin.buffer.read(65537)
if not 0 < len(wire) <= 65536 or len(sizes) != len(names) or any(type(n) is not int or n <= 0 for n in sizes):
    raise ValueError('V3 packet size or count differs')
body = zlib.decompress(base64.b64decode(wire, validate=True))
if len(body) != sum(sizes):
    raise ValueError('V3 unpacked length differs')
snapshot.mkdir()
members, pos = [], 0
for name, size in zip(names, sizes):
    path = snapshot/name
    data = body[pos:pos+size]
    with path.open('xb') as out:
        out.write(data)
    if path.read_bytes() != data:
        raise RuntimeError('first V3 source copy differs')
    pos += size
    members.append(dict(name=name, bytes=size))
report = dict(state='V3_OPERATIONAL_SOURCE_INSTALLED_ONLY', members=members,
              first_copy_bytes_compared=True, scientific_execution=False)
with (snapshot/'SOURCE_READY.json').open('x') as out:
    json.dump(report,out,sort_keys=True)
print(json.dumps(report,sort_keys=True))
""" % (str(worker.SNAPSHOT), str(worker.DATA/worker.NAME), NAMES)
