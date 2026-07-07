import pytest
import time
import os
import sys
import subprocess
import signal

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from client_lib import DFSClient

MASTER_HOST = "127.0.0.1"
MASTER_PORT = 5000


@pytest.fixture(scope="module")
def cluster():
    processes = []
    root = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
    os.chdir(root)
    master_proc = subprocess.Popen(
        [sys.executable, "master_server.py"],
        cwd=root,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    processes.append(master_proc)
    time.sleep(1)
    node1 = subprocess.Popen(
        [sys.executable, "storage_node.py", "5001"],
        cwd=root,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    processes.append(node1)
    time.sleep(0.5)
    node2 = subprocess.Popen(
        [sys.executable, "storage_node.py", "5002"],
        cwd=root,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    processes.append(node2)
    time.sleep(0.5)
    node3 = subprocess.Popen(
        [sys.executable, "storage_node.py", "5003"],
        cwd=root,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    processes.append(node3)
    time.sleep(2)
    yield processes
    for p in processes:
        try:
            p.terminate()
            p.wait(timeout=3)
        except Exception:
            try:
                p.kill()
            except Exception:
                pass


@pytest.fixture
def client():
    c = DFSClient()
    c.register("testuser_repl", "testpass123")
    return c


def test_upload_and_list(client):
    data = b"Hello, Distributed File System!" * 1000
    resp = client.upload(data)
    assert resp.get("success"), f"Upload failed: {resp.get('error')}"
    file_id = resp["file_id"]
    list_resp = client.list_files()
    assert list_resp.get("success")
    file_ids = [f["file_id"] for f in list_resp["files"]]
    assert file_id in file_ids


def test_upload_and_download(client):
    original = b"Test data for download verification \x00\x01\x02\xff" * 500
    resp = client.upload(original)
    assert resp.get("success")
    file_id = resp["file_id"]
    dl = client.download(file_id)
    assert dl.get("success"), f"Download failed: {dl.get('error')}"
    assert dl["data"] == original, "Downloaded data does not match original"


def test_replication_factor(client):
    data = b"Replication test data" * 2000
    resp = client.upload(data)
    assert resp.get("success")
    file_id = resp["file_id"]
    list_resp = client.list_files()
    for f in list_resp["files"]:
        if f["file_id"] == file_id:
            assert f["total_replicas"] > 0, "File has no replicas"
            break


def test_multi_version(client):
    data_v1 = b"Version 1 content" * 500
    resp1 = client.upload(data_v1)
    assert resp1.get("success")
    file_id = resp1["file_id"]
    data_v2 = b"Version 2 content - updated" * 500
    resp2 = client.upload(data_v2)
    assert resp2.get("success")
    assert resp2["version"] == 2
    hist = client.get_version_history(file_id)
    assert hist.get("success")
    assert len(hist["versions"]) >= 2
    dl_v1 = client.download(file_id, version=1)
    assert dl_v1.get("success")
    assert dl_v1["data"] == data_v1
    dl_v2 = client.download(file_id, version=2)
    assert dl_v2.get("success")
    assert dl_v2["data"] == data_v2


def test_file_sharing(client):
    c2 = DFSClient()
    c2.register("testuser_sharing", "sharepass456")
    data = b"Shared file content" * 300
    resp = client.upload(data)
    assert resp.get("success")
    file_id = resp["file_id"]
    share_resp = client.share(file_id, "testuser_sharing", "read")
    assert share_resp.get("success")
    list2 = c2.list_files()
    assert list2.get("success")
    shared_files = [f for f in list2["files"] if f["file_id"] == file_id]
    assert len(shared_files) > 0
    assert not shared_files[0].get("owner")


def test_health_check(client):
    health = client.get_cluster_health()
    assert health.get("success")
    nodes = health.get("nodes", [])
    assert len(nodes) >= 3
    alive = sum(1 for n in nodes if n.get("status") == "alive")
    assert alive >= 2
