import streamlit as st
import time
import os
import tempfile
from client_lib import DFSClient

st.set_page_config(
    page_title="Distributed File Storage",
    page_icon="\U0001F4E1",
    layout="wide",
    initial_sidebar_state="expanded",
)

CUSTOM_CSS = """
<style>
    /* === GLOBAL DARK THEME === */
    .stApp {
        background-color: #0a0e17;
        color: #c8d6e5;
    }
    .stApp > header {
        background-color: #0a0e17;
    }
    .stSidebar {
        background-color: #0d1117;
        border-right: 1px solid #1e2a3a;
    }
    .stSidebar .sidebar-content {
        background-color: #0d1117;
    }
    .stButton > button {
        background: linear-gradient(135deg, #00d2ff, #3a7bd5);
        color: #fff;
        border: none;
        border-radius: 6px;
        padding: 0.5rem 1.5rem;
        font-weight: 600;
        transition: all 0.3s ease;
        box-shadow: 0 0 20px rgba(0, 210, 255, 0.2);
    }
    .stButton > button:hover {
        transform: translateY(-2px);
        box-shadow: 0 0 30px rgba(0, 210, 255, 0.4);
    }
    .stTextInput > div > div > input {
        background-color: #151e2a;
        border: 1px solid #1e2a3a;
        border-radius: 6px;
        color: #c8d6e5;
    }
    .stTextInput > div > div > input:focus {
        border-color: #00d2ff;
        box-shadow: 0 0 10px rgba(0, 210, 255, 0.15);
    }
    .stSelectbox > div > div {
        background-color: #151e2a;
        border-color: #1e2a3a;
        color: #c8d6e5;
    }
    h1, h2, h3 {
        color: #e8eef5;
        font-weight: 600;
    }
    h1 {
        background: linear-gradient(135deg, #00d2ff, #3a7bd5);
        -webkit-background-clip: text;
        -webkit-text-fill-color: transparent;
        font-size: 2.2rem;
    }
    .mono-hash {
        font-family: 'Cascadia Code', 'Fira Code', 'JetBrains Mono', monospace;
        font-size: 0.8rem;
        color: #4a9eff;
        background: rgba(0, 210, 255, 0.08);
        padding: 2px 6px;
        border-radius: 4px;
    }
    .card {
        background: #0d1117;
        border: 1px solid #1e2a3a;
        border-radius: 10px;
        padding: 1.5rem;
        margin-bottom: 1rem;
        transition: border-color 0.3s ease;
    }
    .card:hover {
        border-color: #00d2ff;
    }
    .node-alive {
        color: #00ff88;
        font-weight: 600;
    }
    .node-dead {
        color: #ff3355;
        font-weight: 600;
    }
    .status-green { color: #00ff88; }
    .status-yellow { color: #ffcc00; }
    .status-red { color: #ff3355; }
    .stDataFrame {
        background-color: #0d1117;
    }
    .stDataFrame [data-testid="StyledDataFrameDataRow"] {
        background-color: #0d1117;
    }
    .stProgress > div > div > div {
        background: linear-gradient(90deg, #00d2ff, #3a7bd5);
    }
    .stTabs [data-baseweb="tab-list"] {
        gap: 2px;
        background-color: #0d1117;
    }
    .stTabs [data-baseweb="tab"] {
        background-color: #151e2a;
        border-radius: 6px 6px 0 0;
        padding: 8px 20px;
        color: #c8d6e5;
    }
    .stTabs [aria-selected="true"] {
        background-color: #1e2a3a;
        border-bottom: 2px solid #00d2ff;
    }
    .stAlert {
        background-color: #151e2a;
        border: 1px solid #1e2a3a;
        border-radius: 6px;
        color: #c8d6e5;
    }
    footer { display: none; }
    .upload-status {
        font-family: 'Cascadia Code', monospace;
        font-size: 0.85rem;
        background: #0d1117;
        padding: 0.5rem;
        border-radius: 6px;
        margin: 0.25rem 0;
    }
    .sidebar-section {
        padding: 0.5rem 0;
        border-bottom: 1px solid #1e2a3a;
        margin-bottom: 0.5rem;
    }
    .user-badge {
        background: linear-gradient(135deg, #00d2ff22, #3a7bd522);
        border: 1px solid #00d2ff44;
        border-radius: 20px;
        padding: 4px 14px;
        font-size: 0.85rem;
        display: inline-block;
    }
</style>
"""


def init_client():
    if "client" not in st.session_state:
        st.session_state.client = DFSClient()
    return st.session_state.client


def show_login_register():
    st.markdown("<h1 style='text-align: center; padding-top: 2rem;'>\U0001F4E1 Distributed File System</h1>", unsafe_allow_html=True)
    st.markdown(
        "<p style='text-align: center; color: #6b7c93; margin-bottom: 2rem;'>Secure, replicated, encrypted storage cluster</p>",
        unsafe_allow_html=True,
    )
    col1, col2, col3 = st.columns([1, 2, 1])
    with col2:
        try:
            client = init_client()
            test = client._master_request("ping", {})
            if not test.get("success") and "refused" in test.get("error", ""):
                st.error("\U0001F6AB Cannot connect to master server")
                st.markdown(
                    "<div class='card' style='text-align: center; padding: 2rem;'>"
                    "<p style='font-size: 1.1rem; color: #ffcc00;'>The cluster is not running.</p>"
                    "<p style='color: #6b7c93;'>Start the cluster first:</p>"
                    "<p style='font-family: monospace; background: #151e2a; padding: 0.5rem; border-radius: 6px;'>"
                    "powershell -ExecutionPolicy Bypass -File run\\start_cluster.ps1</p>"
                    "<p style='color: #6b7c93; font-size: 0.9rem;'>Then refresh this page.</p>"
                    "</div>",
                    unsafe_allow_html=True,
                )
                return
        except Exception:
            pass
        tab1, tab2 = st.tabs(["Login", "Register"])
        with tab1:
            with st.form("login_form"):
                username = st.text_input("Username", placeholder="Enter your username")
                password = st.text_input("Password", type="password", placeholder="Enter your password")
                submitted = st.form_submit_button("Login", use_container_width=True)
                if submitted:
                    if not username or not password:
                        st.error("Please fill in all fields")
                    else:
                        client = init_client()
                        resp = client.login(username, password)
                        if resp.get("success"):
                            st.session_state.logged_in = True
                            st.session_state.username = username
                            st.rerun()
                        else:
                            st.error(resp.get("error", "Login failed"))
        with tab2:
            with st.form("register_form"):
                reg_user = st.text_input("Choose a username", placeholder="Min 3 characters")
                reg_pass = st.text_input("Choose a password", type="password", placeholder="Min 4 characters")
                reg_confirm = st.text_input("Confirm password", type="password")
                submitted = st.form_submit_button("Create Account", use_container_width=True)
                if submitted:
                    if not reg_user or not reg_pass:
                        st.error("Please fill in all fields")
                    elif reg_pass != reg_confirm:
                        st.error("Passwords do not match")
                    elif len(reg_user) < 3 or len(reg_pass) < 4:
                        st.error("Username needs 3+ chars, password 4+ chars")
                    else:
                        client = init_client()
                        resp = client.register(reg_user, reg_pass)
                        if resp.get("success"):
                            st.session_state.logged_in = True
                            st.session_state.username = reg_user
                            st.rerun()
                        else:
                            st.error(resp.get("error", "Registration failed"))


def show_dashboard():
    st.markdown("<h1>\U0001F4CA Dashboard</h1>", unsafe_allow_html=True)
    client = init_client()
    resp = client.list_files()
    if not resp.get("success"):
        st.error(resp.get("error", "Failed to list files"))
        return
    files = resp.get("files", [])
    if not files:
        st.markdown(
            "<div class='card' style='text-align: center; padding: 3rem;'>"
            "<p style='font-size: 1.2rem; color: #6b7c93;'>No files yet</p>"
            "<p>Upload your first file from the <strong>Upload</strong> page.</p></div>",
            unsafe_allow_html=True,
        )
        return
    for f in files:
        rep_ratio = f["live_replicas"] / max(f["total_replicas"], 1)
        if rep_ratio >= 0.66:
            status_color = "status-green"
            status_text = "\U0001F7E2 Healthy"
        elif rep_ratio >= 0.33:
            status_color = "status-yellow"
            status_text = "\U0001F7E1 Degraded"
        else:
            status_color = "status-red"
            status_text = "\U0001F534 Critical"
        owner_tag = "" if f.get("owner") else f"<span class='user-badge'>Shared: {f.get('permission', 'read')}</span>"
        st.markdown(
            f"<div class='card'>"
            f"<div style='display: flex; justify-content: space-between; align-items: center;'>"
            f"<div><strong>{f['filename']}</strong> {owner_tag}</div>"
            f"<div class='{status_color}'>{status_text} ({f['live_replicas']}/{f['total_replicas']} replicas)</div>"
            f"</div>"
            f"<div style='display: flex; gap: 2rem; margin-top: 0.5rem; font-size: 0.85rem; color: #6b7c93;'>"
            f"<span>Size: {_fmt_size(f['size'])}</span>"
            f"<span>Versions: {f['version_count']}</span>"
            f"<span>ID: <span class='mono-hash'>{f['file_id'][:12]}...</span></span>"
            f"<span>Created: {f['created_at'][:10]}</span>"
            f"</div>"
            f"</div>",
            unsafe_allow_html=True,
        )


def _fmt_size(size):
    for unit in ("B", "KB", "MB", "GB"):
        if size < 1024:
            return f"{size:.1f} {unit}"
        size /= 1024
    return f"{size:.1f} TB"


def show_upload():
    st.markdown("<h1>\U0001F4E4 Upload File</h1>", unsafe_allow_html=True)
    client = init_client()
    uploaded = st.file_uploader("Choose a file", label_visibility="collapsed")
    if uploaded is not None:
        col1, col2 = st.columns([3, 1])
        with col1:
            st.markdown(
                f"<div class='card'><strong>{uploaded.name}</strong> &mdash; {_fmt_size(uploaded.size)}</div>",
                unsafe_allow_html=True,
            )
        with col2:
            if st.button("Upload Now", type="primary", use_container_width=True):
                progress_bar = st.progress(0, text="Preparing...")
                status_placeholder = st.empty()
                progress_bar.progress(10, text="Reading file...")
                data = uploaded.getvalue()
                progress_bar.progress(30, text="Chunking and uploading...")
                resp = client.upload(data, filename=uploaded.name)
                if resp.get("success"):
                    progress_bar.progress(80, text="Verifying...")
                    st.success(f"Uploaded successfully!")
                    st.markdown(
                        f"<div class='card'>"
                        f"<p><strong>File ID:</strong> <span class='mono-hash'>{resp['file_id']}</span></p>"
                        f"<p><strong>Version:</strong> {resp['version']}</p>"
                        f"<p><strong>Size:</strong> {_fmt_size(resp['size'])}</p>"
                        f"<p><strong>Checksum:</strong> <span class='mono-hash'>{resp['checksum'][:16]}...</span></p>",
                        unsafe_allow_html=True,
                    )
                    results = resp.get("replication_results", [])
                    success_count = sum(1 for r in results if r.get("success"))
                    st.markdown(
                        f"<p><strong>Replication:</strong> {success_count}/{len(results)} chunks stored</p>",
                        unsafe_allow_html=True,
                    )
                    seen_nodes = set()
                    for r in results:
                        if r.get("success"):
                            n = r["node"]
                            key = f"{n['host']}:{n['port']}"
                            if key not in seen_nodes:
                                seen_nodes.add(key)
                                st.markdown(
                                    f"<div class='upload-status'>\u2705 Stored on node <strong>{n['node_id']}</strong> ({n['host']}:{n['port']})</div>",
                                    unsafe_allow_html=True,
                                )
                    progress_bar.progress(100, text="Complete!")
                else:
                    progress_bar.progress(0)
                    st.error(resp.get("error", "Upload failed"))


def show_download():
    st.markdown("<h1>\U0001F4E5 Download File</h1>", unsafe_allow_html=True)
    client = init_client()
    resp = client.list_files()
    if not resp.get("success"):
        st.error(resp.get("error"))
        return
    files = resp.get("files", [])
    if not files:
        st.info("No files available")
        return
    file_map = {f"{f['filename']} ({f['file_id'][:8]}...)": f for f in files}
    selected_label = st.selectbox("Select a file", list(file_map.keys()))
    f = file_map[selected_label]
    col1, col2 = st.columns([1, 1])
    with col1:
        version = None
        if f["version_count"] > 1:
            version = st.number_input("Version (leave blank for latest)", min_value=1, max_value=f["version_count"], value=f["current_version"])
        else:
            st.markdown(f"<p>Version: <strong>{f['current_version']}</strong></p>", unsafe_allow_html=True)
    with col2:
        if st.button("Download", type="primary", use_container_width=True):
            progress = st.progress(0, text="Requesting file...")
            dl_resp = client.download(f["file_id"], version=version)
            if dl_resp.get("success"):
                progress.progress(70, text="Verifying checksum...")
                progress.progress(100, text="Complete!")
                st.success(f"Downloaded: {dl_resp['filename']} ({_fmt_size(dl_resp['size'])})")
                st.markdown(
                    f"<div class='card'>"
                    f"<p><strong>Version:</strong> {dl_resp['version']}</p>"
                    f"<p><strong>Size:</strong> {_fmt_size(dl_resp['size'])}</p>"
                    f"<p><strong>Checksum:</strong> <span class='mono-hash'>{dl_resp['checksum'][:20]}...</span></p>"
                    f"<p style='color: #00ff88;'>\u2705 Checksum verified</p>"
                    f"</div>",
                    unsafe_allow_html=True,
                )
                with tempfile.NamedTemporaryFile(delete=False, suffix=f"_{dl_resp['filename']}") as tmp:
                    tmp.write(dl_resp["data"])
                    tmp_path = tmp.name
                with open(tmp_path, "rb") as fh:
                    st.download_button(
                        "Save to local machine",
                        data=fh,
                        file_name=dl_resp["filename"],
                        mime="application/octet-stream",
                    )
                os.unlink(tmp_path)
            else:
                progress.progress(0)
                st.error(dl_resp.get("error", "Download failed"))


def show_version_history():
    st.markdown("<h1>\U0001F4DC Version History</h1>", unsafe_allow_html=True)
    client = init_client()
    resp = client.list_files()
    if not resp.get("success"):
        st.error(resp.get("error"))
        return
    files = resp.get("files", [])
    if not files:
        st.info("No files available")
        return
    file_map = {f"{f['filename']}": f for f in files}
    selected = st.selectbox("Select a file", list(file_map.keys()))
    f = file_map[selected]
    vresp = client.get_version_history(f["file_id"])
    if not vresp.get("success"):
        st.error(vresp.get("error"))
        return
    versions = vresp.get("versions", [])
    if not versions:
        st.info("No version history")
        return
    for v in versions:
        col1, col2, col3 = st.columns([2, 1, 1])
        with col1:
            st.markdown(
                f"<div class='card'>"
                f"<strong>Version {v['version_number']}</strong> &mdash; {_fmt_size(v['size'])}"
                f"<br><span style='color: #6b7c93; font-size: 0.85rem;'>Uploaded by {v.get('uploaded_by', 'unknown')} on {v['created_at'][:19]}</span>"
                f"<br><span class='mono-hash'>{v['checksum'][:20]}...</span>"
                f"</div>",
                unsafe_allow_html=True,
            )
        with col2:
            if st.button("Download", key=f"dl_v_{f['file_id']}_{v['version_number']}", use_container_width=True):
                dl = client.download(f["file_id"], version=v["version_number"])
                if dl.get("success"):
                    st.success("Downloaded!")
                    with tempfile.NamedTemporaryFile(delete=False, suffix=f"_v{v['version_number']}_{dl['filename']}") as tmp:
                        tmp.write(dl["data"])
                        tmp_path = tmp.name
                    with open(tmp_path, "rb") as fh:
                        st.download_button("Save", data=fh, file_name=dl["filename"])
                    os.unlink(tmp_path)
        with col3:
            is_current = v["version_number"] == f.get("current_version", 0)
            if is_current:
                st.markdown("<span class='status-green'>Current</span>", unsafe_allow_html=True)
            else:
                st.markdown("<span style='color: #6b7c93;'>Archived</span>", unsafe_allow_html=True)


def show_sharing():
    st.markdown("<h1>\U0001F91D File Sharing</h1>", unsafe_allow_html=True)
    client = init_client()
    tab1, tab2 = st.tabs(["Share a File", "Shared With Me"])
    with tab1:
        resp = client.list_files()
        if not resp.get("success"):
            st.error(resp.get("error"))
            return
        files = resp.get("files", [])
        my_files = [f for f in files if f.get("owner")]
        if not my_files:
            st.info("You don't have any files to share")
        else:
            file_map = {f"{f['filename']} ({f['file_id'][:8]}...)": f for f in my_files}
            selected = st.selectbox("File to share", list(file_map.keys()))
            f = file_map[selected]
            users_resp = client.get_users()
            if users_resp.get("success"):
                other_users = [u["username"] for u in users_resp["users"] if u["username"] != st.session_state.username]
                if other_users:
                    col1, col2 = st.columns([2, 1])
                    with col1:
                        target_user = st.selectbox("Share with user", other_users)
                    with col2:
                        permission = st.selectbox("Permission", ["read", "write"])
                    if st.button("Share", type="primary", use_container_width=True):
                        sresp = client.share(f["file_id"], target_user, permission)
                        if sresp.get("success"):
                            st.success(f"Shared '{f['filename']}' with {target_user} ({permission})")
                        else:
                            st.error(sresp.get("error", "Share failed"))
                else:
                    st.info("No other users to share with")
    with tab2:
        shared = [f for f in resp.get("files", []) if not f.get("owner")]
        if not shared:
            st.info("No files have been shared with you")
        else:
            for f in shared:
                st.markdown(
                    f"<div class='card'>"
                    f"<strong>{f['filename']}</strong> &mdash; Permission: <span class='user-badge'>{f.get('permission', 'read')}</span>"
                    f"<br><span style='color: #6b7c93; font-size: 0.85rem;'>{_fmt_size(f['size'])} &middot; {f['version_count']} versions</span>"
                    f"</div>",
                    unsafe_allow_html=True,
                )


def show_admin():
    st.markdown("<h1>\U0001F52C Cluster Health</h1>", unsafe_allow_html=True)
    client = init_client()
    placeholder = st.empty()
    auto = st.checkbox("Auto-refresh (every 5s)", value=True)
    while True:
        with placeholder.container():
            resp = client.get_cluster_health()
            if not resp.get("success"):
                st.error(resp.get("error"))
                return
            nodes = resp.get("nodes", [])
            total_chunks = sum(n.get("chunk_count", 0) for n in nodes)
            total_disk = sum(n.get("disk_used", 0) for n in nodes)
            alive = sum(1 for n in nodes if n.get("status") == "alive")
            dead = sum(1 for n in nodes if n.get("status") == "dead")
            col1, col2, col3, col4 = st.columns(4)
            with col1:
                st.markdown(
                    f"<div class='card' style='text-align: center;'><strong style='font-size: 1.5rem;'>{len(nodes)}</strong><br>Nodes</div>",
                    unsafe_allow_html=True,
                )
            with col2:
                st.markdown(
                    f"<div class='card' style='text-align: center;'><strong style='font-size: 1.5rem; color: #00ff88;'>{alive}</strong><br>Alive</div>",
                    unsafe_allow_html=True,
                )
            with col3:
                st.markdown(
                    f"<div class='card' style='text-align: center;'><strong style='font-size: 1.5rem; color: #ff3355;'>{dead}</strong><br>Dead</div>",
                    unsafe_allow_html=True,
                )
            with col4:
                st.markdown(
                    f"<div class='card' style='text-align: center;'><strong style='font-size: 1.5rem;'>{total_chunks}</strong><br>Chunks</div>",
                    unsafe_allow_html=True,
                )
            for n in nodes:
                status_str = "node-alive" if n.get("status") == "alive" else "node-dead"
                status_icon = "\U0001F7E2" if n.get("status") == "alive" else "\U0001F534"
                last_hb = n.get("last_heartbeat", "never")[:19] if n.get("last_heartbeat") else "never"
                st.markdown(
                    f"<div class='card'>"
                    f"<div style='display: flex; justify-content: space-between; align-items: center;'>"
                    f"<div><strong>{n['node_id']}</strong> <span class='{status_str}'>{status_icon} {n.get('status', 'unknown').upper()}</span></div>"
                    f"<div style='font-size: 0.85rem; color: #6b7c93;'>{n['host']}:{n['port']}</div>"
                    f"</div>"
                    f"<div style='display: flex; gap: 2rem; margin-top: 0.5rem; font-size: 0.85rem; color: #6b7c93;'>"
                    f"<span>Chunks: {n.get('chunk_count', 0)}</span>"
                    f"<span>Disk: {_fmt_size(n.get('disk_used', 0))}</span>"
                    f"<span>Last heartbeat: {last_hb}</span>"
                    f"</div>"
                    f"</div>",
                    unsafe_allow_html=True,
                )
        if not auto:
            break
        time.sleep(5)
        if not auto:
            break
        st.rerun()


def main():
    st.markdown(CUSTOM_CSS, unsafe_allow_html=True)
    if "logged_in" not in st.session_state:
        st.session_state.logged_in = False
    if not st.session_state.logged_in:
        show_login_register()
        return
    with st.sidebar:
        st.markdown(
            f"<div style='text-align: center; padding: 1rem 0;'>"
            f"<h2 style='font-size: 1.3rem; margin: 0;'>\U0001F4E1 DFS</h2>"
            f"<div class='user-badge' style='margin-top: 0.5rem;'>\U0001F464 {st.session_state.username}</div>"
            f"</div>",
            unsafe_allow_html=True,
        )
        st.markdown("<hr style='border-color: #1e2a3a;'>", unsafe_allow_html=True)
        page = st.radio(
            "Navigation",
            ["Dashboard", "Upload", "Download", "Version History", "Sharing", "Cluster Health"],
            label_visibility="collapsed",
            index=0,
        )
        st.markdown("<hr style='border-color: #1e2a3a;'>", unsafe_allow_html=True)
        if st.button("Logout", use_container_width=True):
            st.session_state.logged_in = False
            st.session_state.pop("username", None)
            st.session_state.pop("client", None)
            st.rerun()
    pages = {
        "Dashboard": show_dashboard,
        "Upload": show_upload,
        "Download": show_download,
        "Version History": show_version_history,
        "Sharing": show_sharing,
        "Cluster Health": show_admin,
    }
    pages[page]()


if __name__ == "__main__":
    main()
