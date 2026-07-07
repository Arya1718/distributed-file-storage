import socket
import threading
import sqlite3
import uuid
import time
import json
import hashlib
import yaml
import bcrypt
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime

from utils.protocol import create_socket, send_message, recv_message

CONFIG_PATH = "config.yaml"


def load_config():
    with open(CONFIG_PATH, "r") as f:
        return yaml.safe_load(f)


config = load_config()


class MasterServer:
    def __init__(self):
        self.host = config["master"]["host"]
        self.port = config["master"]["port"]
        self.replication_factor = config["master"]["replication_factor"]
        self.heartbeat_interval = config["master"]["heartbeat_interval"]
        self.db_path = config["database"]["path"]
        self.executor = ThreadPoolExecutor(max_workers=20)
        self._init_db()
        self.node_list = []
        self.node_index = 0
        self.lock = threading.Lock()
        self.running = True
        self._tokens = {}

    def _init_db(self):
        self.conn = sqlite3.connect(self.db_path, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        with open("db/schema.sql", "r") as f:
            self.conn.executescript(f.read())
        self.conn.commit()

    def _db(self):
        return self.conn

    def start(self):
        server = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        server.bind((self.host, self.port))
        server.listen(50)
        print(f"[Master] Listening on {self.host}:{self.port}")
        threading.Thread(target=self._heartbeat_checker, daemon=True).start()
        while self.running:
            try:
                client, addr = server.accept()
                self.executor.submit(self._handle_client, client, addr)
            except Exception as e:
                if self.running:
                    print(f"[Master] Accept error: {e}")

    def stop(self):
        self.running = False

    def _handle_client(self, client, addr):
        try:
            msg = recv_message(client)
            msg_type = msg.get("type")
            data = msg.get("data", {})
            token = msg.get("token")
            print(f"[Master] Request: {msg_type} from {addr}")
            if msg_type in ("register", "login", "register_node", "heartbeat", "ping"):
                response = getattr(self, f"_{msg_type}")(data)
            else:
                user_id = self._verify_token(token)
                if not user_id:
                    response = {"success": False, "error": "Invalid or expired token"}
                else:
                    handler = getattr(self, f"_{msg_type}", None)
                    if handler:
                        response = handler(data, user_id)
                    else:
                        response = {"success": False, "error": f"Unknown type: {msg_type}"}
            send_message(client, response)
        except Exception as e:
            print(f"[Master] Error handling client {addr}: {e}")
        finally:
            try:
                client.close()
            except Exception:
                pass

    def _ping(self, data):
        return {"success": True, "status": "alive"}

    def _register(self, data):
        username = data.get("username", "").strip()
        password = data.get("password", "")
        if not username or not password:
            return {"success": False, "error": "Username and password required"}
        if len(username) < 3 or len(password) < 4:
            return {"success": False, "error": "Username min 3 chars, password min 4 chars"}
        db = self._db()
        cur = db.execute("SELECT id FROM users WHERE username = ?", (username,))
        if cur.fetchone():
            return {"success": False, "error": "Username already exists"}
        pw_hash = bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")
        cur = db.execute("INSERT INTO users (username, password_hash) VALUES (?, ?)", (username, pw_hash))
        db.commit()
        user_id = cur.lastrowid
        token = self._generate_token(user_id)
        return {"success": True, "token": token, "user_id": user_id, "username": username}

    def _login(self, data):
        username = data.get("username", "").strip()
        password = data.get("password", "")
        db = self._db()
        cur = db.execute("SELECT id, password_hash FROM users WHERE username = ?", (username,))
        row = cur.fetchone()
        if not row:
            return {"success": False, "error": "Invalid username or password"}
        if not bcrypt.checkpw(password.encode("utf-8"), row["password_hash"].encode("utf-8")):
            return {"success": False, "error": "Invalid username or password"}
        token = self._generate_token(row["id"])
        return {"success": True, "token": token, "user_id": row["id"], "username": username}

    def _generate_token(self, user_id):
        raw = f"{user_id}:{uuid.uuid4()}:{time.time()}"
        token = hashlib.sha256(raw.encode()).hexdigest()
        self._tokens[token] = user_id
        return token

    def _verify_token(self, token):
        if not token:
            return None
        return self._tokens.get(token)

    def _upload_request(self, data, user_id):
        filename = data.get("filename")
        size = data.get("size", 0)
        checksum = data.get("checksum", "")
        chunk_count = data.get("chunk_count", 1)
        chunks = data.get("chunks", [])
        if not filename:
            return {"success": False, "error": "Filename required"}
        db = self._db()
        file_id = str(uuid.uuid4())
        cur = db.execute("SELECT id FROM files WHERE filename = ? AND owner_id = ?", (filename, user_id))
        existing = cur.fetchone()
        version = 1
        if existing:
            file_id = existing["id"]
            cur = db.execute("SELECT MAX(version_number) as mv FROM file_versions WHERE file_id = ?", (file_id,))
            row = cur.fetchone()
            version = (row["mv"] or 0) + 1
        now = datetime.utcnow().isoformat()
        if version == 1:
            db.execute(
                "INSERT OR REPLACE INTO files (id, filename, owner_id, size, checksum, current_version, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (file_id, filename, user_id, size, checksum, version, now, now),
            )
        else:
            db.execute(
                "UPDATE files SET size = ?, checksum = ?, current_version = ?, updated_at = ? WHERE id = ?",
                (size, checksum, version, now, file_id),
            )
        chunk_ids = []
        with self.lock:
            alive_nodes = self._get_alive_nodes()
        for ci in chunks:
            chunk_index = ci["index"]
            chunk_checksum = ci["checksum"]
            chunk_size = ci["size"]
            cur = db.execute(
                "INSERT INTO file_chunks (file_id, version_number, chunk_index, chunk_checksum, size) VALUES (?, ?, ?, ?, ?)",
                (file_id, version, chunk_index, chunk_checksum, chunk_size),
            )
            chunk_id = cur.lastrowid
            chunk_ids.append(chunk_id)
        db.execute(
            "INSERT INTO file_versions (file_id, version_number, size, checksum, chunk_count, uploaded_by) VALUES (?, ?, ?, ?, ?, ?)",
            (file_id, version, size, checksum, chunk_count, user_id),
        )
        db.commit()
        assigned = []
        for i, chunk_id in enumerate(chunk_ids):
            nodes_for_chunk = self._assign_nodes(alive_nodes, i)
            for node in nodes_for_chunk:
                db.execute(
                    "INSERT INTO chunk_replicas (chunk_id, node_id, status) VALUES (?, ?, 'active')",
                    (chunk_id, node["node_id"]),
                )
                db.execute(
                    "UPDATE storage_nodes SET chunk_count = chunk_count + 1 WHERE node_id = ?",
                    (node["node_id"],),
                )
            assigned.append({"chunk_id": chunk_id, "chunk_index": i, "nodes": nodes_for_chunk})
        db.commit()
        return {
            "success": True,
            "file_id": file_id,
            "version": version,
            "chunks": [
                {
                    "chunk_id": c["chunk_id"],
                    "chunk_index": c["chunk_index"],
                    "nodes": [{"node_id": n["node_id"], "host": n["host"], "port": n["port"]} for n in c["nodes"]],
                }
                for c in assigned
            ],
        }

    def _get_alive_nodes(self):
        db = self._db()
        cur = db.execute(
            "SELECT node_id, host, port, chunk_count FROM storage_nodes WHERE status = 'alive' ORDER BY chunk_count ASC"
        )
        return [dict(row) for row in cur.fetchall()]

    def _assign_nodes(self, nodes, seed):
        if not nodes:
            return []
        factor = min(self.replication_factor, len(nodes))
        chosen = []
        used = set()
        idx = (self.node_index + seed) % len(nodes)
        for _ in range(factor * 2):
            if len(chosen) >= factor:
                break
            node = nodes[idx % len(nodes)]
            if node["node_id"] not in used:
                chosen.append(node)
                used.add(node["node_id"])
            idx += 1
            if idx % len(nodes) == 0:
                idx = (self.node_index + seed + 1) % len(nodes)
        with self.lock:
            self.node_index = (self.node_index + 1) % max(1, len(nodes))
        return chosen

    def _download_request(self, data, user_id):
        file_id = data.get("file_id")
        version = data.get("version")
        db = self._db()
        if version:
            cur = db.execute(
                "SELECT * FROM file_versions WHERE file_id = ? AND version_number = ?",
                (file_id, version),
            )
        else:
            cur = db.execute(
                "SELECT fv.* FROM file_versions fv JOIN files f ON f.id = fv.file_id WHERE fv.file_id = ? AND fv.version_number = f.current_version",
                (file_id,),
            )
        ver_row = cur.fetchone()
        if not ver_row:
            return {"success": False, "error": "File or version not found"}
        cur = db.execute("SELECT * FROM files WHERE id = ?", (file_id,))
        file_row = cur.fetchone()
        if not file_row:
            return {"success": False, "error": "File not found"}
        if not self._has_access(file_id, user_id, file_row["owner_id"]):
            return {"success": False, "error": "Access denied"}
        cur = db.execute(
            "SELECT * FROM file_chunks WHERE file_id = ? AND version_number = ? ORDER BY chunk_index",
            (file_id, ver_row["version_number"]),
        )
        chunk_rows = cur.fetchall()
        chunks_info = []
        for cr in chunk_rows:
            cur = db.execute(
                "SELECT cr.*, sn.host, sn.port, sn.status as node_status FROM chunk_replicas cr JOIN storage_nodes sn ON sn.node_id = cr.node_id WHERE cr.chunk_id = ? AND cr.status = 'active'",
                (cr["id"],),
            )
            replicas = [dict(r) for r in cur.fetchall() if r["node_status"] == "alive"]
            if not replicas:
                replicas = [dict(r) for r in cur.fetchall()]
            chunks_info.append(
                {
                    "chunk_index": cr["chunk_index"],
                    "size": cr["size"],
                    "checksum": cr["chunk_checksum"],
                    "nodes": [
                        {"node_id": r["node_id"], "host": r["host"], "port": r["port"]}
                        for r in replicas
                    ],
                }
            )
        return {
            "success": True,
            "file_id": file_id,
            "filename": file_row["filename"],
            "size": ver_row["size"],
            "checksum": ver_row["checksum"],
            "version": ver_row["version_number"],
            "chunks": chunks_info,
        }

    def _has_access(self, file_id, user_id, owner_id):
        if user_id == owner_id:
            return True
        db = self._db()
        cur = db.execute(
            "SELECT id FROM shares WHERE file_id = ? AND shared_with_id = ?",
            (file_id, user_id),
        )
        return cur.fetchone() is not None

    def _delete_request(self, data, user_id):
        file_id = data.get("file_id")
        db = self._db()
        cur = db.execute("SELECT owner_id FROM files WHERE id = ?", (file_id,))
        row = cur.fetchone()
        if not row:
            return {"success": False, "error": "File not found"}
        if row["owner_id"] != user_id:
            return {"success": False, "error": "Only owner can delete"}
        cur = db.execute(
            "SELECT DISTINCT chunk_id FROM chunk_replicas WHERE chunk_id IN (SELECT id FROM file_chunks WHERE file_id = ?)",
            (file_id,),
        )
        cur = db.execute(
            "SELECT fc.id as chunk_id, fc.chunk_index, fc.version_number, cr.node_id FROM file_chunks fc LEFT JOIN chunk_replicas cr ON cr.chunk_id = fc.id WHERE fc.file_id = ?",
            (file_id,),
        )
        replicas = [dict(r) for r in cur.fetchall()]
        node_files = {}
        for r in replicas:
            nid = r["node_id"]
            if nid not in node_files:
                node_files[nid] = set()
            node_files[nid].add((file_id, r["version_number"]))
        db.execute("DELETE FROM chunk_replicas WHERE chunk_id IN (SELECT id FROM file_chunks WHERE file_id = ?)", (file_id,))
        db.execute("DELETE FROM file_chunks WHERE file_id = ?", (file_id,))
        db.execute("DELETE FROM file_versions WHERE file_id = ?", (file_id,))
        db.execute("DELETE FROM shares WHERE file_id = ?", (file_id,))
        db.execute("DELETE FROM files WHERE id = ?", (file_id,))
        db.commit()
        for nid, chunks in node_files.items():
            try:
                node_info = dict(
                    db.execute("SELECT host, port FROM storage_nodes WHERE node_id = ?", (nid,)).fetchone()
                )
                sock = create_socket(node_info["host"], node_info["port"])
                send_message(sock, {"type": "delete_file", "data": {"file_id": file_id}})
                recv_message(sock)
                sock.close()
            except Exception:
                pass
        return {"success": True}

    def _list_files(self, data, user_id):
        db = self._db()
        cur = db.execute(
            """SELECT f.id, f.filename, f.size, f.current_version, f.created_at, f.checksum,
                      (SELECT COUNT(*) FROM file_versions fv WHERE fv.file_id = f.id) as version_count
               FROM files f WHERE f.owner_id = ? ORDER BY f.updated_at DESC""",
            (user_id,),
        )
        files = []
        for row in cur.fetchall():
            row = dict(row)
            cur2 = db.execute(
                "SELECT COUNT(DISTINCT cr.id) as total, COUNT(DISTINCT CASE WHEN sn.status = 'alive' AND cr.status = 'active' THEN cr.id END) as live FROM chunk_replicas cr JOIN storage_nodes sn ON sn.node_id = cr.node_id WHERE cr.chunk_id IN (SELECT id FROM file_chunks WHERE file_id = ?)",
                (row["id"],),
            )
            rep_row = cur2.fetchone()
            total_replicas = rep_row["total"] if rep_row else 0
            live_replicas = rep_row["live"] if rep_row else 0
            files.append(
                {
                    "file_id": row["id"],
                    "filename": row["filename"],
                    "size": row["size"],
                    "version_count": row["version_count"],
                    "current_version": row["current_version"],
                    "created_at": row["created_at"],
                    "checksum": row["checksum"],
                    "total_replicas": total_replicas,
                    "live_replicas": live_replicas,
                    "owner": True,
                }
            )
        cur = db.execute(
            """SELECT f.id, f.filename, f.size, f.current_version, f.created_at, s.permission,
                      (SELECT COUNT(*) FROM file_versions fv WHERE fv.file_id = f.id) as version_count
               FROM shares s JOIN files f ON f.id = s.file_id WHERE s.shared_with_id = ?""",
            (user_id,),
        )
        for row in cur.fetchall():
            row = dict(row)
            cur2 = db.execute(
                "SELECT COUNT(DISTINCT cr.id) as total, COUNT(DISTINCT CASE WHEN sn.status = 'alive' AND cr.status = 'active' THEN cr.id END) as live FROM chunk_replicas cr JOIN storage_nodes sn ON sn.node_id = cr.node_id WHERE cr.chunk_id IN (SELECT id FROM file_chunks WHERE file_id = ?)",
                (row["id"],),
            )
            rep_row = cur2.fetchone()
            total_replicas = rep_row["total"] if rep_row else 0
            live_replicas = rep_row["live"] if rep_row else 0
            files.append(
                {
                    "file_id": row["id"],
                    "filename": row["filename"],
                    "size": row["size"],
                    "version_count": row["version_count"],
                    "current_version": row["current_version"],
                    "created_at": row["created_at"],
                    "total_replicas": total_replicas,
                    "live_replicas": live_replicas,
                    "owner": False,
                    "permission": row["permission"],
                }
            )
        return {"success": True, "files": files}

    def _share_file(self, data, user_id):
        file_id = data.get("file_id")
        username = data.get("username", "").strip()
        permission = data.get("permission", "read")
        if permission not in ("read", "write"):
            return {"success": False, "error": "Permission must be 'read' or 'write'"}
        db = self._db()
        cur = db.execute("SELECT owner_id FROM files WHERE id = ?", (file_id,))
        row = cur.fetchone()
        if not row:
            return {"success": False, "error": "File not found"}
        if row["owner_id"] != user_id:
            return {"success": False, "error": "Only owner can share"}
        cur = db.execute("SELECT id FROM users WHERE username = ?", (username,))
        target = cur.fetchone()
        if not target:
            return {"success": False, "error": f"User '{username}' not found"}
        if target["id"] == user_id:
            return {"success": False, "error": "Cannot share with yourself"}
        try:
            db.execute(
                "INSERT INTO shares (file_id, owner_id, shared_with_id, permission) VALUES (?, ?, ?, ?)",
                (file_id, user_id, target["id"], permission),
            )
            db.commit()
        except sqlite3.IntegrityError:
            db.execute(
                "UPDATE shares SET permission = ? WHERE file_id = ? AND shared_with_id = ?",
                (permission, file_id, target["id"]),
            )
            db.commit()
        return {"success": True, "shared_with": username, "permission": permission}

    def _get_versions(self, data, user_id):
        file_id = data.get("file_id")
        db = self._db()
        cur = db.execute("SELECT owner_id FROM files WHERE id = ?", (file_id,))
        row = cur.fetchone()
        if not row:
            return {"success": False, "error": "File not found"}
        if not self._has_access(file_id, user_id, row["owner_id"]):
            return {"success": False, "error": "Access denied"}
        cur = db.execute(
            """SELECT fv.version_number, fv.size, fv.checksum, fv.chunk_count, fv.created_at, u.username as uploaded_by
               FROM file_versions fv JOIN users u ON u.id = fv.uploaded_by
               WHERE fv.file_id = ? ORDER BY fv.version_number DESC""",
            (file_id,),
        )
        versions = [dict(r) for r in cur.fetchall()]
        return {"success": True, "versions": versions}

    def _get_cluster_health(self, data, user_id):
        db = self._db()
        cur = db.execute(
            "SELECT node_id, host, port, status, chunk_count, disk_used, last_heartbeat FROM storage_nodes ORDER BY node_id"
        )
        nodes = [dict(r) for r in cur.fetchall()]
        return {"success": True, "nodes": nodes}

    def _get_users(self, data, user_id):
        db = self._db()
        cur = db.execute("SELECT id, username FROM users ORDER BY username")
        users = [{"id": r["id"], "username": r["username"]} for r in cur.fetchall()]
        return {"success": True, "users": users}

    def _register_node(self, data, user_id=None):
        node_id = data.get("node_id")
        host = data.get("host")
        port = data.get("port")
        if not node_id or not host or not port:
            return {"success": False, "error": "Missing node info"}
        db = self._db()
        db.execute(
            "INSERT OR REPLACE INTO storage_nodes (node_id, host, port, status, last_heartbeat) VALUES (?, ?, ?, 'alive', ?)",
            (node_id, host, port, datetime.utcnow().isoformat()),
        )
        db.commit()
        print(f"[Master] Storage node registered: {node_id} ({host}:{port})")
        return {"success": True, "node_id": node_id}

    def _heartbeat(self, data, user_id=None):
        node_id = data.get("node_id")
        chunk_count = data.get("chunk_count", 0)
        disk_used = data.get("disk_used", 0)
        if not node_id:
            return {"success": False, "error": "node_id required"}
        db = self._db()
        db.execute(
            "UPDATE storage_nodes SET status = 'alive', chunk_count = ?, disk_used = ?, last_heartbeat = ? WHERE node_id = ?",
            (chunk_count, disk_used, datetime.utcnow().isoformat(), node_id),
        )
        db.commit()
        return {"success": True}

    def _heartbeat_checker(self):
        while self.running:
            time.sleep(self.heartbeat_interval)
            try:
                db = self._db()
                cutoff = datetime.utcnow().timestamp() - self.heartbeat_interval * 3
                cutoff_iso = datetime.utcfromtimestamp(cutoff).isoformat()
                cur = db.execute(
                    "SELECT node_id FROM storage_nodes WHERE status = 'alive' AND (last_heartbeat IS NULL OR last_heartbeat < ?)",
                    (cutoff_iso,),
                )
                dead_nodes = [r["node_id"] for r in cur.fetchall()]
                for nid in dead_nodes:
                    print(f"[Master] Node {nid} marked dead (missed heartbeat)")
                    db.execute("UPDATE storage_nodes SET status = 'dead' WHERE node_id = ?", (nid,))
                db.commit()
                if dead_nodes:
                    self._re_replicate()
            except Exception as e:
                print(f"[Master] Heartbeat checker error: {e}")

    def _re_replicate(self):
        db = self._db()
        cur = db.execute(
            """SELECT fc.file_id, fc.version_number, fc.id as chunk_id, fc.chunk_index,
                      COUNT(cr.id) as replica_count
               FROM file_chunks fc
               LEFT JOIN chunk_replicas cr ON cr.chunk_id = fc.id AND cr.status = 'active' AND cr.node_id IN (SELECT node_id FROM storage_nodes WHERE status = 'alive')
               GROUP BY fc.id
               HAVING replica_count < ?""",
            (self.replication_factor,),
        )
        under_replicated = cur.fetchall()
        if not under_replicated:
            return
        alive_nodes = self._get_alive_nodes()
        if len(alive_nodes) < 1:
            print("[Master] No alive nodes for re-replication")
            return
        print(f"[Master] Re-replicating {len(under_replicated)} chunks")
        for chunk in under_replicated:
            missing = self.replication_factor - chunk["replica_count"]
            cur2 = db.execute(
                "SELECT node_id FROM chunk_replicas WHERE chunk_id = ? AND status = 'active'",
                (chunk["chunk_id"],),
            )
            existing_nodes = {r["node_id"] for r in cur2.fetchall()}
            available = [n for n in alive_nodes if n["node_id"] not in existing_nodes]
            for node in available[:missing]:
                source_node = None
                for en in existing_nodes:
                    sn = dict(
                        db.execute("SELECT host, port FROM storage_nodes WHERE node_id = ?", (en,)).fetchone()
                    )
                    if sn:
                        try:
                            sock = create_socket(sn["host"], sn["port"])
                            send_message(
                                sock,
                                {
                                    "type": "retrieve_chunk",
                                    "data": {
                                        "file_id": chunk["file_id"],
                                        "version": chunk["version_number"],
                                        "chunk_index": chunk["chunk_index"],
                                    },
                                },
                            )
                            resp = recv_message(sock)
                            sock.close()
                            if resp.get("success"):
                                source_node = {"host": sn["host"], "port": sn["port"]}
                                chunk_data_encoded = resp.get("data")
                                break
                        except Exception:
                            continue
                if not source_node:
                    continue
                try:
                    sock = create_socket(node["host"], node["port"])
                    send_message(
                        sock,
                        {
                            "type": "store_chunk",
                            "data": {
                                "file_id": chunk["file_id"],
                                "version": chunk["version_number"],
                                "chunk_index": chunk["chunk_index"],
                                "data": chunk_data_encoded,
                                "checksum": "",
                            },
                        },
                    )
                    resp = recv_message(sock)
                    sock.close()
                    if resp.get("success"):
                        db.execute(
                            "INSERT INTO chunk_replicas (chunk_id, node_id, status) VALUES (?, ?, 'active')",
                            (chunk["chunk_id"], node["node_id"]),
                        )
                        db.execute(
                            "UPDATE storage_nodes SET chunk_count = chunk_count + 1 WHERE node_id = ?",
                            (node["node_id"],),
                        )
                        print(f"[Master] Re-replicated chunk {chunk['chunk_id']} to {node['node_id']}")
                except Exception as e:
                    print(f"[Master] Failed to re-replicate to {node['node_id']}: {e}")
            db.commit()


if __name__ == "__main__":
    server = MasterServer()
    try:
        server.start()
    except KeyboardInterrupt:
        print("\n[Master] Shutting down...")
        server.stop()
