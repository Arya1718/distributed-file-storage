import socket
import threading
import os
import time
import json
import yaml
import hashlib
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime

from utils.protocol import create_socket, send_message, recv_message
from utils.compression_utils import compress, decompress
from utils.crypto_utils import derive_key, encrypt_data, decrypt_data

CONFIG_PATH = "config.yaml"


def load_config():
    with open(CONFIG_PATH, "r") as f:
        return yaml.safe_load(f)


config = load_config()


class StorageNode:
    def __init__(self, node_id, host, port, storage_path):
        self.node_id = node_id
        self.host = host
        self.port = port
        self.storage_path = storage_path
        self.master_host = config["master"]["host"]
        self.master_port = config["master"]["port"]
        self.heartbeat_interval = config["master"]["heartbeat_interval"]
        self.encryption_enabled = config["encryption"]["enabled"]
        self.executor = ThreadPoolExecutor(max_workers=10)
        self.running = True
        self.chunk_count = 0
        self.disk_used = 0
        os.makedirs(self.storage_path, exist_ok=True)
        self._scan_existing()

    def _scan_existing(self):
        count = 0
        disk = 0
        for root, dirs, files in os.walk(self.storage_path):
            for f in files:
                fpath = os.path.join(root, f)
                try:
                    disk += os.path.getsize(fpath)
                    count += 1
                except Exception:
                    pass
        self.chunk_count = count
        self.disk_used = disk

    def start(self):
        server = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        server.bind((self.host, self.port))
        server.listen(20)
        print(f"[Node {self.node_id}] Listening on {self.host}:{self.port}, storage: {self.storage_path}")
        self._register_with_master()
        threading.Thread(target=self._heartbeat_loop, daemon=True).start()
        while self.running:
            try:
                client, addr = server.accept()
                self.executor.submit(self._handle_client, client, addr)
            except Exception as e:
                if self.running:
                    print(f"[Node {self.node_id}] Accept error: {e}")

    def stop(self):
        self.running = False

    def _register_with_master(self):
        try:
            sock = create_socket(self.master_host, self.master_port)
            send_message(
                sock,
                {
                    "type": "register_node",
                    "data": {
                        "node_id": self.node_id,
                        "host": self.host,
                        "port": self.port,
                    },
                },
            )
            resp = recv_message(sock)
            sock.close()
            if resp.get("success"):
                print(f"[Node {self.node_id}] Registered with master")
            else:
                print(f"[Node {self.node_id}] Registration failed: {resp.get('error')}")
        except Exception as e:
            print(f"[Node {self.node_id}] Registration error: {e}")

    def _heartbeat_loop(self):
        while self.running:
            time.sleep(self.heartbeat_interval)
            try:
                self._scan_existing()
                sock = create_socket(self.master_host, self.master_port)
                send_message(
                    sock,
                    {
                        "type": "heartbeat",
                        "data": {
                            "node_id": self.node_id,
                            "chunk_count": self.chunk_count,
                            "disk_used": self.disk_used,
                        },
                    },
                )
                recv_message(sock)
                sock.close()
            except Exception as e:
                print(f"[Node {self.node_id}] Heartbeat error: {e}")

    def _handle_client(self, client, addr):
        try:
            msg = recv_message(client)
            msg_type = msg.get("type")
            data = msg.get("data", {})
            print(f"[Node {self.node_id}] Request: {msg_type} from {addr}")
            handler = getattr(self, f"_handle_{msg_type}", None)
            if handler:
                response = handler(data)
            else:
                response = {"success": False, "error": f"Unknown type: {msg_type}"}
            send_message(client, response)
        except Exception as e:
            print(f"[Node {self.node_id}] Error: {e}")
            try:
                send_message(client, {"success": False, "error": str(e)})
            except Exception:
                pass
        finally:
            try:
                client.close()
            except Exception:
                pass

    def _chunk_path(self, file_id, version, chunk_index):
        d = os.path.join(self.storage_path, file_id, f"v{version}")
        os.makedirs(d, exist_ok=True)
        return os.path.join(d, f"{chunk_index}.chunk")

    def _get_encryption_key(self, file_id):
        return derive_key(f"{self.node_id}:{file_id}")

    def _handle_store_chunk(self, data):
        file_id = data["file_id"]
        version = data["version"]
        chunk_index = data["chunk_index"]
        chunk_data_b64 = data["data"]
        checksum = data.get("checksum", "")
        import base64
        chunk_data = base64.b64decode(chunk_data_b64)
        compressed = compress(chunk_data)
        if self.encryption_enabled:
            key = self._get_encryption_key(file_id)
            stored = encrypt_data(compressed, key)
        else:
            stored = compressed
        path = self._chunk_path(file_id, version, chunk_index)
        with open(path, "wb") as f:
            f.write(stored)
        self.chunk_count += 1
        self.disk_used += len(stored)
        return {"success": True}

    def _handle_retrieve_chunk(self, data):
        file_id = data["file_id"]
        version = data["version"]
        chunk_index = data["chunk_index"]
        path = self._chunk_path(file_id, version, chunk_index)
        if not os.path.exists(path):
            return {"success": False, "error": "Chunk not found"}
        with open(path, "rb") as f:
            stored = f.read()
        if self.encryption_enabled:
            key = self._get_encryption_key(file_id)
            try:
                compressed = decrypt_data(stored, key)
            except Exception:
                return {"success": False, "error": "Decryption failed"}
        else:
            compressed = stored
        chunk_data = decompress(compressed)
        import base64
        chunk_data_b64 = base64.b64encode(chunk_data).decode("utf-8")
        return {"success": True, "data": chunk_data_b64}

    def _handle_delete_chunk(self, data):
        file_id = data["file_id"]
        version = data.get("version")
        chunk_index = data.get("chunk_index")
        if chunk_index is not None and version is not None:
            path = self._chunk_path(file_id, version, chunk_index)
            if os.path.exists(path):
                os.remove(path)
                self.chunk_count -= 1
                self.disk_used -= os.path.getsize(path) if os.path.exists(path) else 0
            return {"success": True}
        else:
            return self._handle_delete_file({"file_id": file_id})

    def _handle_delete_file(self, data):
        file_id = data["file_id"]
        d = os.path.join(self.storage_path, file_id)
        if os.path.exists(d):
            import shutil
            size = 0
            count = 0
            for root, dirs, files in os.walk(d):
                for f in files:
                    try:
                        size += os.path.getsize(os.path.join(root, f))
                        count += 1
                    except Exception:
                        pass
            shutil.rmtree(d)
            self.chunk_count -= count
            self.disk_used -= size
        return {"success": True}

    def _handle_health_check(self, data):
        return {"success": True, "chunk_count": self.chunk_count, "disk_used": self.disk_used}


def run_node(node_id, host, port, storage_path):
    node = StorageNode(node_id, host, port, storage_path)
    try:
        node.start()
    except KeyboardInterrupt:
        print(f"\n[Node {node_id}] Shutting down...")
        node.stop()


if __name__ == "__main__":
    import sys
    if len(sys.argv) > 1:
        arg = sys.argv[1]
        for n in config["storage"]["nodes"]:
            path_name = os.path.basename(n["path"].rstrip("/\\"))
            if path_name == arg or str(n["port"]) == arg:
                run_node(str(n["port"]), n["host"], n["port"], n["path"])
                break
        else:
            print(f"Unknown node: {arg}")
            print("Usage: python storage_node.py <node_id|port>")
    else:
        for n in config["storage"]["nodes"]:
            import subprocess
            subprocess.Popen(
                [sys.executable, __file__, str(n["port"])],
                cwd=os.path.dirname(os.path.abspath(__file__)),
            )
