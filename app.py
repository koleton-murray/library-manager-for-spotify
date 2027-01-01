import base64
from core.loading import flush_toasts, loading_task, queue_toast
from datetime import datetime
import html
import io
from pathlib import Path
import time

from PIL import Image
from spotipy.exceptions import SpotifyException
import streamlit as st
import streamlit.components.v1 as components

from core.auth import (
    clear_credentials,
    clear_rate_limit,
    get_current_user,
    get_rate_limit_reset,
    get_spotify_client,
    record_rate_limit,
)
from core.playlist_grid import render_playlist_grid
from core.scan_cache import (
    format_relative_time,
    get_cached_overview,
    save_cached_overview,
)
from core.tracks import fetch_editable_playlists, get_playlist_count
from core.ui import render_page_header

ICON_PATH = Path(__file__).parent / "assets" / "icon.png"

st.set_page_config(
    page_title="Spotify Library Manager",
    page_icon=Image.open(ICON_PATH).resize((64, 64)),
    layout="centered",
    initial_sidebar_state="expanded",
)


@st.cache_data
def get_icon_data_uri(path: Path, size: int) -> str:
    img = Image.open(path).convert("RGBA").resize((size, size), Image.Resampling.LANCZOS)
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    encoded = base64.b64encode(buf.getvalue()).decode("utf-8")
    return f"data:image/png;base64,{encoded}"


SIDEBAR_ICON_URI = get_icon_data_uri(ICON_PATH, 112)
SMALL_ICON_URI = get_icon_data_uri(ICON_PATH, 44)

st.logo(SIDEBAR_ICON_URI, icon_image=SMALL_ICON_URI, size="large")

my_stats_page = st.Page("pages/my_stats.py", title="My Stats", icon=":material/bar_chart:")

sync_liked_songs_page = st.Page("pages/sync_liked_songs.py", title="Sync Liked Songs", icon=":material/sync:")
copy_songs_page = st.Page("pages/copy_songs.py", title="Copy Songs", icon=":material/content_copy:")
remove_shared_songs_page = st.Page("pages/remove_shared_songs.py", title="Remove Shared Songs", icon=":material/playlist_remove:")

remove_songs_page = st.Page("pages/remove_songs.py", title="Remove Songs", icon=":material/delete_sweep:")
remove_duplicate_songs_page = st.Page("pages/remove_duplicate_songs.py", title="Remove Duplicate Songs", icon=":material/filter_none:")
remove_unavailable_songs_page = st.Page("pages/remove_unavailable_songs.py", title="Remove Unavailable Songs", icon=":material/music_off:")

manage_playlists_page = st.Page("pages/manage_playlists.py", title="Manage Playlists", icon=":material/tune:")
export_playlists_page = st.Page("pages/export_playlists.py", title="Export Playlists", icon=":material/download:")
import_playlists_page = st.Page("pages/import_playlists.py", title="Import Playlists", icon=":material/upload:")

TOOL_GROUPS = {
    "Insights": [
        (my_stats_page, "View your top tracks and artists over time with charts, and save snapshots as playlists."),
    ],
    "Between Playlists": [
        (sync_liked_songs_page, "Mirror your Liked Songs into a shareable playlist so friends can listen along."),
        (copy_songs_page, "Copy unique songs from one playlist into another without adding duplicates."),
        (remove_shared_songs_page, "Remove songs from one playlist if they already exist in another—leaving only the unique tracks behind."),
    ],
    "Single Playlist": [
        (remove_songs_page, "Browse any playlist or Liked Songs newest-first and batch-remove tracks."),
        (remove_duplicate_songs_page, "Find and remove duplicate tracks in any playlist."),
        (remove_unavailable_songs_page, "Clear out grayed-out or region-restricted songs from any playlist."),
    ],
    "Manage & Backup": [
        (manage_playlists_page, "Edit playlist names and descriptions, or clean up empty and unwanted playlists."),
        (export_playlists_page, "Back up playlists to CSV or JSON files (bundles into a ZIP for multiple playlists)."),
        (import_playlists_page, "Restore a playlist from a CSV/JSON backup or paste a list of songs to match and import."),
    ],
}


def load_library_overview(sp):
    playlists = fetch_editable_playlists(sp)
    liked_total = sp.current_user_saved_tracks(limit=1).get("total", 0)
    save_cached_overview(playlists, liked_total)
    return {
        "playlists": playlists,
        "liked_total": liked_total,
        "scanned_at": time.time(),
    }


def home_page():
    sp = get_spotify_client()
    user = get_current_user(sp)

    if "library_overview" not in st.session_state:
        cached = get_cached_overview()
        if cached:
            st.session_state.library_overview = cached
            st.session_state.playlists = cached["playlists"]
        else:
            with loading_task("Loading your Spotify library...", done_label="Library loaded") as task:
                task.write("Fetching playlists and Liked Songs count...")
                overview = load_library_overview(sp)
                st.session_state.library_overview = overview
                st.session_state.playlists = overview["playlists"]

    overview = st.session_state.library_overview
    playlists = st.session_state.playlists

    # --- Home Header ---
    last_synced = format_relative_time(overview.get("scanned_at"))
    if render_page_header(
        ":material/library_music: Library Overview",
        caption=f"Cached library overview · last refreshed {last_synced}" if last_synced else None,
        refresh_key="overview_refresh_btn",
    ):
        with loading_task("Refreshing your Spotify library...", done_label="Library refreshed") as task:
            task.write("Fetching latest playlists and track counts...")
            overview = load_library_overview(sp)
            st.session_state.library_overview = overview
            st.session_state.playlists = overview["playlists"]
        queue_toast("Library refreshed!", icon="✅")
        st.rerun()


    # --- Library Stats ---
    public_count = sum(1 for p in playlists if p.get("public"))
    private_count = sum(1 for p in playlists if not p.get("public"))
    total_pl_tracks = sum(c for p in playlists if isinstance((c := get_playlist_count(p)), int))

    m1, m2, m3, m4 = st.columns(4)
    m1.metric("Liked Songs", f"{overview['liked_total']:,}")
    m2.metric("Editable Playlists", len(playlists))
    m3.metric("Public / Private", f"{public_count} / {private_count}")
    m4.metric("Tracks in Playlists", f"{total_pl_tracks:,}")

    # --- Collapsible Playlist Cards ---
    with st.expander(f"View all {len(playlists)} editable playlists", expanded=False):
        render_playlist_grid(
            playlists,
            key="overview",
            action_label=None,
            include_liked=False,
        )

    st.divider()

    # --- Tool Cards ---
    st.header("Tools")
    for group_name, tools in TOOL_GROUPS.items():
        st.subheader(group_name)
        for page, description in tools:
            with st.container(border=True):
                c1, c2 = st.columns([4, 1], vertical_alignment="center")
                with c1:
                    st.markdown(f"**{page.icon} {page.title}**")
                    st.caption(description)
                with c2:
                    st.page_link(page, label="Open →", width="stretch")

    st.divider()
    st.info(
        "**Note:** Spotify enforces a strict 24-hour API quota for personal apps "
        "(a rolling 24-hour window from your API activity rather than a midnight reset). "
        "Use the app carefully—avoid rapid clicking or refreshing repeatedly to stay under the limit.",
        icon="ℹ️",
    )



@st.fragment(run_every="1s")
def render_rate_limit_banner():
    reset_at = get_rate_limit_reset()
    remaining = int(reset_at - time.time()) if reset_at else 0
    reason = st.session_state.get("demo_reason", "Rate limit reached")

    col_msg, col_btn = st.columns([4, 1], vertical_alignment="center")
    with col_msg:
        if reset_at and remaining > 0:
            hrs, rem = divmod(remaining, 3600)
            mins, secs = divmod(rem, 60)
            reset_clock = datetime.fromtimestamp(reset_at).strftime("%I:%M %p").lstrip("0")
            st.warning(
                "**Demo Mode** — Spotify API rate limit reached.  \n"
                f"Resets in **{hrs:02d}h {mins:02d}m {secs:02d}s** (around **{reset_clock}**)."
            )
            
        elif reset_at and remaining <= 0:
            st.info("**Rate limit window should be clear.** Click **Retry Connection** to reconnect.")

        else:
            st.warning(f"**Demo Mode** — Running on dummy data ({reason}).")

    with col_btn:
        if st.button("Retry Connection", width="stretch"):
            clear_rate_limit()
            for key in ["demo_mode", "demo_reason", "current_user", "library_overview", "playlists"]:
                st.session_state.pop(key, None)
            for key in list(st.session_state.keys()):
                if key.startswith("top_data_"):
                    st.session_state.pop(key, None)
            st.rerun(scope="app")


pg = st.navigation({
    "": [
        st.Page(home_page, title="Library Overview", icon=":material/library_music:", default=True),
    ],
    "Insights": [my_stats_page],
    "Between Playlists": [sync_liked_songs_page, copy_songs_page, remove_shared_songs_page],
    "Single Playlist": [remove_songs_page, remove_duplicate_songs_page, remove_unavailable_songs_page],
    "Manage & Backup": [manage_playlists_page, export_playlists_page, import_playlists_page],
})

# --- Global Top Bar & Sidebar Styling (appears on every page) ---
sp_nav = get_spotify_client()
nav_user = get_current_user(sp_nav)
nav_name = html.escape(nav_user.get("display_name") or nav_user["id"])
nav_url = (nav_user.get("external_urls") or {}).get("spotify")
nav_imgs = nav_user.get("images") or []
nav_avatar = (
    f'<img src="{nav_imgs[0]["url"]}" style="width:28px; height:28px; border-radius:50%; object-fit:cover; display:block;" />'
    if nav_imgs
    else ""
)
nav_user_html = (
    f'<a href="{nav_url}" target="_blank" rel="noopener noreferrer" style="color:inherit; text-decoration:none;">{nav_name}</a>'
    if nav_url
    else nav_name
)

st.html(
    f"""
    <style>
        /* Hide the extra horizontal line under the nav links */
        [data-testid="stSidebarNavSeparator"] {{
            display: none;
        }}

        /* Sidebar logo + title side by side */
        [data-testid="stSidebarHeader"] {{
            height: auto !important;
            padding-top: 1.25rem;
            padding-bottom: 0.5rem;
            display: flex;
            align-items: center;
            gap: 12px;
        }}
        [data-testid="stSidebarHeader"] > :first-child {{
            order: 1;
        }}
        [data-testid="stSidebarHeader"] img {{
            width: 56px !important;
            height: 56px !important;
            max-height: none !important;
        }}
        [data-testid="stSidebarHeader"]::after {{
            content: "Spotify Library Manager";
            font-size: 1.05rem;
            font-weight: 700;
            line-height: 1.2;
            color: inherit;
            order: 2;
            margin-right: auto;
        }}
        [data-testid="stSidebarHeader"] [data-testid="stSidebarCollapseButton"] {{
            order: 3;
        }}

        /* Ensure parent containers don't break position: sticky when sidebar collapses */
        [data-testid="stMainBlockContainer"],
        [data-testid="stMainBlockContainer"] [data-testid="stVerticalBlock"] {{
            overflow: visible !important;
        }}

        /* Make the custom top bar sticky with an exact computed background match */
        [data-testid="stElementContainer"]:has(#slm-top-bar) {{
            position: sticky;
            top: 0;
            padding-top: 3.5rem;
            margin-top: -3.5rem;
            z-index: 999;
            background-color: var(--slm-bg, transparent);
        }}
    </style>
    <div id="slm-top-bar" style="display:flex; align-items:center; justify-content:space-between;
                padding:12px 0; border-bottom:1px solid rgba(250,250,250,0.12); margin-bottom:14px;">
        <div id="slm-brand-toggle" title="Open sidebar"
            style="display:flex; align-items:center; gap:8px; font-weight:700; font-size:1.05rem; cursor:pointer; user-select:none;">
            <img src="{SMALL_ICON_URI}" width="22" height="22" style="width:22px; height:22px; border-radius:4px; display:block;" />
            <span>Spotify Library Manager</span>
        </div>
        <div style="display:flex; align-items:center; gap:8px; font-size:0.9rem; opacity:0.85;">
            {nav_avatar}
            <span>{nav_user_html}</span>
        </div>
    </div>
    """
)

components.html(
    """
    <script>
        const doc = window.parent.document;

        function syncTopBarBg() {
            const targets = [
                doc.querySelector('[data-testid="stAppViewContainer"]'),
                doc.querySelector('[data-testid="stApp"]'),
                doc.body,
            ];
            for (const el of targets) {
                if (!el) continue;
                const bg = window.parent.getComputedStyle(el).backgroundColor;
                if (bg && bg !== "rgba(0, 0, 0, 0)" && bg !== "transparent") {
                    doc.documentElement.style.setProperty("--slm-bg", bg);
                    break;
                }
            }
        }
        syncTopBarBg();

        if (!doc.documentElement.dataset.slmThemeBound) {
            doc.documentElement.dataset.slmThemeBound = "true";
            window.parent.matchMedia("(prefers-color-scheme: dark)").addEventListener("change", () => {
                setTimeout(syncTopBarBg, 50);
            });
        }

        const brand = doc.getElementById("slm-brand-toggle");
        if (brand && !brand.dataset.bound) {
            brand.dataset.bound = "true";
            brand.addEventListener("click", () => {
                const expandBtn =
                    doc.querySelector('[data-testid="stExpandSidebarButton"] button') ||
                    doc.querySelector('[data-testid="stExpandSidebarButton"]') ||
                    doc.querySelector('[data-testid="collapsedControl"] button');
                if (expandBtn) {
                    expandBtn.click();
                }
            });
        }
    </script>
    """,
    height=0,
)

with st.sidebar:
    st.html(
        f"""
        <div style="display:flex; align-items:center; gap:10px; padding:12px 4px 2px 4px;
                    border-top:1px solid rgba(250,250,250,0.12);">
            {nav_avatar}
            <div style="min-width:0; line-height:1.2;">
                <div style="font-size:0.88rem; font-weight:600; white-space:nowrap; overflow:hidden; text-overflow:ellipsis;">
                    {nav_user_html}
                </div>
                <div style="font-size:0.75rem; opacity:0.6;">Connected to Spotify</div>
            </div>
        </div>
        """
    )
    with st.popover("Clear Credentials", icon=":material/key:", width="stretch"):
        st.caption("This will remove your saved `.env` keys and `.cache` token so you can re-enter them.")
        if st.button("Confirm & Reset", type="primary", width="stretch"):
            clear_credentials()
            queue_toast("Credentials cleared.", icon="🔑")
            st.rerun()


if st.session_state.get("demo_mode"):
    render_rate_limit_banner()

flush_toasts()
try:
    pg.run()
except SpotifyException as e:
    if e.http_status == 429:
        record_rate_limit(e)
        st.session_state.demo_mode = True
        st.session_state.demo_reason = f"HTTP 429: {e.reason or 'Rate limit reached'}"
        for key in ["current_user", "library_overview", "playlists"]:
            st.session_state.pop(key, None)
        for key in list(st.session_state.keys()):
            if key.startswith("top_data_"):
                st.session_state.pop(key, None)
        st.rerun()
    raise
