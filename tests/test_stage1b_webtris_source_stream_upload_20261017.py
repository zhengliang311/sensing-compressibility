"""First memory-only tar transfer contracts; no network or real payload reads."""
from __future__ import annotations

import io
import json
import tarfile
from types import SimpleNamespace

import pytest

from scripts.revision import upload_stage1b_webtris_source_stream_once_20261017 as upload


class MemoryPath:
    def __init__(self, store, name):
        self.store, self.name = store, name

    def __str__(self):
        return self.name

    def __truediv__(self, name):
        return MemoryPath(self.store, self.name + "/" + name)

    @property
    def parent(self):
        return MemoryPath(self.store, self.name.rsplit("/", 1)[0])

    def stat(self):
        return SimpleNamespace(st_size=len(self.store["files"][self.name]))

    def mkdir(self, *, exist_ok=False, parents=False):
        if self.name in self.store["dirs"] and not exist_ok:
            raise FileExistsError(self.name)
        self.store["dirs"].add(self.name)

    def open(self, mode):
        if mode == "rb":
            value = self.store["files"][self.name]
            if self.store.get("corrupt_readback") and self.name.endswith(".csv.gz"):
                value = b"X" + value[1:]
            return io.BytesIO(value)
        if mode != "xb":
            raise AssertionError("unexpected nonexclusive mode")
        if self.name in self.store["files"]:
            raise FileExistsError(self.name)
        destination, key = self.store["files"], self.name
        class Output(io.BytesIO):
            def close(self):
                if not self.closed:
                    destination[key] = self.getvalue()
                super().close()
        return Output()


def receiver():
    namespace = {"__name__": "memory_only_webtris_receiver"}
    exec(compile(upload.RECEIVER_SOURCE, "<new-webtris-receiver>", "exec"), namespace)
    return namespace["receive_archive"]


def source_fixture():
    names = [("raw/20240101_20240324/site_101_20240101_20240324.csv.gz", b"\x1f\x8bsource-bytes"),
             ("webtris_sites.csv", b"id,name\n101,test\n")]
    store = {"dirs": {"local"}, "files": {"local/" + name: body for name, body in names}}
    records = [dict(source_relative=name, relative_path=name, bytes=len(body)) for name, body in names]
    archive = io.BytesIO()
    sent = upload.write_archive(archive, records, repository=MemoryPath(store, "local"))
    return names, records, archive.getvalue(), sent


def test_single_memory_tar_preserves_bytes_and_publishes_complete_last():
    names, records, archive, sent = source_fixture()
    remote = {"dirs": set(), "files": {}}
    output = io.StringIO()
    result = receiver()(io.BytesIO(archive), MemoryPath(remote, "new"), 2, sum(row["bytes"] for row in records), output)
    assert result["destination_readback_digests_match"] is True
    assert sent["files_sent"] == 2
    for name, body in names:
        assert remote["files"]["new/" + name] == body
    assert list(remote["files"])[-1] == "new/complete.json"
    assert len(output.getvalue().splitlines()) == 2


def test_destination_digest_mismatch_keeps_partial_files_without_complete():
    _names, records, archive, _sent = source_fixture()
    remote = {"dirs": set(), "files": {}, "corrupt_readback": True}
    with pytest.raises(RuntimeError, match="digests differ"):
        receiver()(io.BytesIO(archive), MemoryPath(remote, "new"), 2, sum(row["bytes"] for row in records), io.StringIO())
    assert "new/complete.json" not in remote["files"]
    assert any(name.endswith(".csv.gz") for name in remote["files"])


def test_existing_target_is_neither_overwritten_nor_resumed():
    _names, records, archive, _sent = source_fixture()
    remote = {"dirs": {"new"}, "files": {"new/original": b"preserved"}}
    with pytest.raises(FileExistsError):
        receiver()(io.BytesIO(archive), MemoryPath(remote, "new"), 2, sum(row["bytes"] for row in records), io.StringIO())
    assert remote["files"] == {"new/original": b"preserved"}


def test_interrupted_stream_without_digest_footer_cannot_publish_complete():
    names, records, _archive, _sent = source_fixture()
    stream = io.BytesIO()
    with tarfile.open(fileobj=stream, mode="w|", format=tarfile.USTAR_FORMAT) as archive:
        upload.add_bytes(archive, "transfer_scope.json", upload.canonical(dict(schema=upload.SCHEMA,
            files=[dict(relative_path=row["relative_path"], bytes=row["bytes"]) for row in records])))
        for name, body in names:
            upload.add_bytes(archive, name, body)
    remote = {"dirs": set(), "files": {}}
    with pytest.raises(RuntimeError, match="manifest member differs"):
        receiver()(io.BytesIO(stream.getvalue()), MemoryPath(remote, "new"), 2,
                   sum(row["bytes"] for row in records), io.StringIO())
    assert "new/complete.json" not in remote["files"]
