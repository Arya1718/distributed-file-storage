# Distributed File Storage System

A production-style distributed file storage system built in Python, demonstrating socket programming, multithreading, replication, encryption, compression, versioning, and file sharing with a Streamlit web UI.

## Architecture

```
+-------------------+      +-------------------+
|                   |      |                   |
|   Streamlit UI    |      |   Client Library  |
|    (app.py)       |<---->|   (client_lib.py) |
|                   |      |                   |
+-------------------+      +--------+----------+
                                    |
                          Custom TCP Protocol
                          (length-prefixed JSON)
                                    |
                    +---------------+---------------+
                    |                               |
            +-------v--------+           +----------v---------+
            |   Master       |           |   Storage Nodes    |
            |   Server       |<--------->|   (3+ instances)   |
            |   (metadata)   |  heartbeat|   (chunk storage)  |
            |                |  register |                    |
            +----------------+           +--------------------+
            | SQLite DB      |           | /nodes/nodeX/      |
            +----------------+           +--------------------+
```

Three logical components:

- **Master Server** (`master_server.py`): Coordinates metadata, replica placement, node health, re-replication
- **Storage Nodes** (`storage_node.py`): Store chunks compressed + encrypted at rest; register and heartbeat with master
- **Client Library** (`client_lib.py`): Wraps socket protocol; handles chunking, checksum verification, auth

## Quick Start (Windows)

```powershell
# 1. Install dependencies
pip install -r requirements.txt

# 2. Start the cluster
powershell -ExecutionPolicy Bypass -File run\start_cluster.ps1

# 3. Open browser to http://localhost:8501
```

## Quick Start (Linux/macOS)

```bash
# 1. Install dependencies
pip install -r requirements.txt

# 2. Start the cluster
chmod +x run/start_cluster.sh
./run/start_cluster.sh

# 3. Open browser to http://localhost:8501
```

## Manual Start

```bash
# Terminal 1: Master
python master_server.py

# Terminal 2-4: Storage Nodes (wait ~1s between each)
python storage_node.py 5001
python storage_node.py 5002
python storage_node.py 5003

# Terminal 5: UI
streamlit run app.py
```

## Features

- **Chunked Upload/Download**: Files split into configurable chunks (default 4MB), transferred in parallel
- **Replication**: Every chunk replicated to N storage nodes (configurable, default 3)
- **Auto Re-replication**: Master detects dead nodes via heartbeat and re-replicates lost chunks
- **Encryption at Rest**: Chunks encrypted with Fernet (AES) using per-file derived keys
- **Compression**: zlib compression before storage, decompressed on retrieval
- **User Authentication**: bcrypt-hashed passwords, session tokens
- **Version History**: Every upload of the same filename creates a new version; all versions retained
- **File Sharing**: Share files with other users with read or write permission
- **Cluster Health Dashboard**: Live view of all nodes with auto-refresh

## Simulating Node Failure

```powershell
# Kill a specific node by port
powershell -ExecutionPolicy Bypass -File run\kill_node.ps1 -Port 5002
```

The master will detect the failure within ~15 seconds and automatically re-replicate any chunks that fell below the replication factor.

## Configuration

Edit `config.yaml`:

| Parameter | Default | Description |
|-----------|---------|-------------|
| `master.port` | 5000 | Master server port |
| `master.replication_factor` | 3 | Number of replicas per chunk |
| `master.heartbeat_interval` | 5 | Seconds between heartbeats |
| `storage.chunk_size` | 4194304 | Chunk size in bytes (4MB) |
| `storage.nodes` | 3 nodes | Storage node definitions (host, port, path) |
| `encryption.enabled` | true | Toggle encryption at rest |

## Running Tests

```bash
# Start the cluster first, then:
pytest tests/test_replication.py -v
```

## Project Structure

```
distributed-file-storage/
├── config.yaml              # Cluster configuration
├── master_server.py         # Metadata coordinator
├── storage_node.py          # Chunk storage server
├── client_lib.py            # Client SDK
├── app.py                   # Streamlit UI
├── requirements.txt
├── db/
│   └── schema.sql           # SQLite schema
├── nodes/                   # Storage directories
│   ├── node1/
│   ├── node2/
│   └── node3/
├── utils/
│   ├── protocol.py          # Wire protocol (length-prefixed JSON)
│   ├── crypto_utils.py      # Fernet encryption helpers
│   └── compression_utils.py # zlib compression helpers
├── run/
│   ├── start_cluster.ps1    # Windows startup script
│   ├── start_cluster.sh     # Linux/macOS startup script
│   └── kill_node.ps1        # Node failure simulator (Windows)
└── tests/
    └── test_replication.py  # Integration tests
```

## Scaling to Real Hardware

The architecture maps naturally to physical/VMs:

- Run the master on a dedicated instance with a managed PostgreSQL database
- Deploy each storage node on a separate server with attached volumes
- Replace the socket protocol with gRPC or HTTP for better cross-network performance
- Add TLS to the wire protocol for transport security
