import os
import io
import hashlib
import yaml
from concurrent.futures import ThreadPoolExecutor, as_completed

from utils.protocol import create_socket, send_message, recv_message

CONFIG_PATH = "config.yaml"


def load_config():
    with open(CONFIG_PATH, "r") as f:
        return yaml.safe_load(f)


config = load_config()

CHUNK_SIZE = config["storage"]["chunk_size"]
MASTER_HOST = config["master"]["host"]
MASTER_PORT = config["master"]["port"]


class DFSClient:
    def __init__(self):
        self.token = None
        self.user_id = None
        self.username = None

    def _master_request(self, msg_type, data=None):
        if data is None:
            data = {}
        try:
            sock = create_socket(MASTER_HOST, MASTER_PORT)
        except ConnectionRefusedError:
            return {"success": False, "error": f"Cannot connect to master at {MASTER_HOST}:{MASTER_PORT}. Is the cluster running?"}
        except Exception as e:
            return {"success": False, "error": f"Connection error: {e}"}
        try:
            payload = {"type": msg_type, "data": data}
            if self.token:
                payload["token"] = self.token
            send_message(sock, payload)
            return recv_message(sock)
        finally:
            sock.close()

    def register(self, username, password):
        resp = self._master_request("register", {"username": username, "password": password})
        if resp.get("success"):
            self.token = resp["token"]
            self.user_id = resp["user_id"]
            self.username = resp.get("username", username)
        return resp

    def login(self, username, password):
        resp = self._master_request("login", {"username": username, "password": password})
        if resp.get("success"):
            self.token = resp["token"]
            self.user_id = resp["user_id"]
            self.username = resp.get("username", username)
        return resp

    def _compute_checksum(self, data):
        return hashlib.sha256(data).hexdigest()

    def _chunk_data(self, data):
        chunks = []
        offset = 0
        index = 0
        while offset < len(data):
            chunk = data[offset : offset + CHUNK_SIZE]
            chunks.append({"index": index, "data": chunk, "checksum": self._compute_checksum(chunk)})
            offset += CHUNK_SIZE
            index += 1
        return chunks

    def upload(self, file_path, filename=None):
        if isinstance(file_path, str):
            with open(file_path, "rb") as f:
                data = f.read()
            filename = filename or os.path.basename(file_path)
        elif isinstance(file_path, bytes):
            data = file_path
            filename = filename or "unnamed"
        else:
            try:
                data = file_path.read()
                filename = filename or getattr(file_path, "name", "unnamed")
            except Exception:
                raise ValueError("file_path must be a path string, bytes, or file-like object")
        chunks = self._chunk_data(data)
        file_checksum = self._compute_checksum(data)
        chunk_meta = [
            {"index": c["index"], "size": len(c["data"]), "checksum": c["checksum"]} for c in chunks
        ]
        resp = self._master_request(
            "upload_request",
            {
                "filename": filename,
                "size": len(data),
                "checksum": file_checksum,
                "chunk_count": len(chunks),
                "chunks": chunk_meta,
            },
        )
        if not resp.get("success"):
            return resp
        file_id = resp["file_id"]
        version = resp["version"]
        assigned_chunks = resp.get("chunks", [])
        results = []

        def send_chunk_to_node(chunk_info, node_info, chunk_data):
            try:
                sock = create_socket(node_info["host"], node_info["port"])
                import base64
                payload = {
                    "type": "store_chunk",
                    "data": {
                        "file_id": file_id,
                        "version": version,
                        "chunk_index": chunk_info["chunk_index"],
                        "data": base64.b64encode(chunk_data).decode("utf-8"),
                        "checksum": chunks[chunk_info["chunk_index"]]["checksum"],
                    },
                }
                send_message(sock, payload)
                resp = recv_message(sock)
                sock.close()
                return resp.get("success"), node_info
            except Exception as e:
                return False, node_info

        with ThreadPoolExecutor(max_workers=10) as executor:
            futures = []
            for ac in assigned_chunks:
                ci = ac["chunk_index"]
                chunk_data = chunks[ci]["data"]
                for node in ac["nodes"]:
                    futures.append(executor.submit(send_chunk_to_node, ac, node, chunk_data))
            for future in as_completed(futures):
                success, node_info = future.result()
                results.append({"node": node_info, "success": success})
        return {
            "success": True,
            "file_id": file_id,
            "version": version,
            "filename": filename,
            "size": len(data),
            "checksum": file_checksum,
            "replication_results": results,
        }

    def download(self, file_id, version=None, output_path=None):
        resp = self._master_request(
            "download_request", {"file_id": file_id, "version": version}
        )
        if not resp.get("success"):
            return resp
        filename = resp["filename"]
        expected_checksum = resp["checksum"]
        chunks_info = resp["chunks"]
        retrieved_chunks = {}

        def fetch_chunk(chunk_info):
            ci = chunk_info["chunk_index"]
            for node in chunk_info["nodes"]:
                try:
                    sock = create_socket(node["host"], node["port"])
                    send_message(
                        sock,
                        {
                            "type": "retrieve_chunk",
                            "data": {
                                "file_id": file_id,
                                "version": resp["version"],
                                "chunk_index": ci,
                            },
                        },
                    )
                    resp_data = recv_message(sock)
                    sock.close()
                    if resp_data.get("success"):
                        import base64
                        chunk_data = base64.b64decode(resp_data["data"])
                        if chunk_info["checksum"]:
                            actual = hashlib.sha256(chunk_data).hexdigest()
                            if actual != chunk_info["checksum"]:
                                continue
                        return ci, chunk_data
                except Exception:
                    continue
            return ci, None

        with ThreadPoolExecutor(max_workers=10) as executor:
            futures = {executor.submit(fetch_chunk, ci): ci for ci in chunks_info}
            for future in as_completed(futures):
                ci, data = future.result()
                if data is not None:
                    retrieved_chunks[ci] = data
        if len(retrieved_chunks) != len(chunks_info):
            missing = set(range(len(chunks_info))) - set(retrieved_chunks.keys())
            return {"success": False, "error": f"Missing chunks: {missing}"}
        assembled = b"".join(retrieved_chunks[i] for i in sorted(retrieved_chunks.keys()))
        actual_checksum = self._compute_checksum(assembled)
        if actual_checksum != expected_checksum:
            return {"success": False, "error": f"Checksum mismatch: expected {expected_checksum}, got {actual_checksum}"}
        if output_path:
            os.makedirs(os.path.dirname(os.path.abspath(output_path)) or ".", exist_ok=True)
            with open(output_path, "wb") as f:
                f.write(assembled)
        return {
            "success": True,
            "filename": filename,
            "data": assembled,
            "size": len(assembled),
            "checksum": actual_checksum,
            "version": resp["version"],
        }

    def delete(self, file_id):
        return self._master_request("delete_request", {"file_id": file_id})

    def list_files(self):
        resp = self._master_request("list_files", {})
        return resp

    def share(self, file_id, username, permission="read"):
        return self._master_request(
            "share_file", {"file_id": file_id, "username": username, "permission": permission}
        )

    def get_version_history(self, file_id):
        return self._master_request("get_versions", {"file_id": file_id})

    def get_cluster_health(self):
        return self._master_request("get_cluster_health", {})

    def get_users(self):
        return self._master_request("get_users", {})
