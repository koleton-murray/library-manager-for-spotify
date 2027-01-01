from collections import Counter

import streamlit as st

from core.auth import get_spotify_client
from core.library import ensure_playlists, refresh_playlists, remove_tracks
from core.loading import loading_task, queue_toast
from core.playlist_grid import render_playlist_grid
from core.scan_cache import (
    format_relative_time,
    get_cached_tracks,
    save_cached_tracks,
)
from core.tracks import fetch_liked_tracks_page, fetch_playlist_tracks
from core.ui import pluralize, render_confirmation_card, render_page_header

PAGE_SIZE = 50

sp = get_spotify_client()
playlists = ensure_playlists(sp)

for key, default in (
    ("rs_active_pl", None),
    ("rs_tracks", []),
    ("rs_total", 0),
    ("rs_complete", False),
    ("rs_scanned_at", None),
    ("rs_visible_count", PAGE_SIZE),
    ("rs_selected_keys", set()),
    ("rs_confirming", False),
    ("rs_search", ""),
    ("rs_sort", "Newest First"),
):
    if key not in st.session_state:
        st.session_state[key] = default


def _track_key(track: dict) -> str:
    return f"{track['uri']}::{track['pos']}"


def _clear_selection_widgets() -> None:
    for k in list(st.session_state.keys()):
        if k.startswith("rs_cb_"):
            st.session_state.pop(k, None)
    st.session_state.rs_selected_keys = set()
    st.session_state.rs_confirming = False


def _reset_browser_state() -> None:
    _clear_selection_widgets()
    st.session_state.rs_visible_count = PAGE_SIZE
    st.session_state.rs_search = ""
    st.session_state.rs_sort = "Newest First"


def _load_playlist(pl: dict, *, force_refresh: bool = False) -> None:
    st.session_state.rs_active_pl = pl
    _reset_browser_state()

    if not force_refresh:
        cached = get_cached_tracks(pl["id"])
        if cached:
            st.session_state.rs_tracks = list(cached["tracks"])
            st.session_state.rs_total = cached.get("total", len(cached["tracks"]))
            st.session_state.rs_complete = bool(cached.get("complete", False))
            st.session_state.rs_scanned_at = cached.get("scanned_at")
            return

    is_liked = bool(pl.get("is_liked"))
    with loading_task(
        f"Loading '{pl['name']}'...",
        done_label=f"Loaded '{pl['name']}'",
        expanded=True,
    ) as task:
        if is_liked:
            task.write(f"Fetching first {PAGE_SIZE} Liked Songs (newest first)...")
            tracks, total = fetch_liked_tracks_page(sp, offset=0, limit=PAGE_SIZE)
            complete = len(tracks) >= total or len(tracks) < PAGE_SIZE
        else:
            task.write("Fetching tracks from Spotify...")
            tracks, _ = fetch_playlist_tracks(sp, pl["id"])
            # Sort newest-first by added_at timestamp, breaking ties by playlist position descending
            tracks.sort(key=lambda t: (t.get("added_at_ts") or t.get("added_at") or "", t["pos"]), reverse=True)
            total = len(tracks)
            complete = True

        scanned_at = save_cached_tracks(pl["id"], tracks, total=total, complete=complete)
        st.session_state.rs_tracks = tracks
        st.session_state.rs_total = total
        st.session_state.rs_complete = complete
        st.session_state.rs_scanned_at = scanned_at


def _load_more_liked(pl: dict) -> None:
    current = st.session_state.rs_tracks
    offset = len(current)
    with loading_task(
        f"Loading next {PAGE_SIZE} Liked Songs...",
        done_label="Loaded more Liked Songs",
        expanded=False,
    ):
        page, total = fetch_liked_tracks_page(sp, offset=offset, limit=PAGE_SIZE)
        if page:
            current = current + page
        complete = not page or len(current) >= total or len(page) < PAGE_SIZE
        scanned_at = save_cached_tracks(pl["id"], current, total=total, complete=complete)
        st.session_state.rs_tracks = current
        st.session_state.rs_total = total
        st.session_state.rs_complete = complete
        st.session_state.rs_scanned_at = scanned_at


def _toggle_track(tkey: str, cb_key: str) -> None:
    selected = set(st.session_state.rs_selected_keys)
    if st.session_state.get(cb_key):
        selected.add(tkey)
    else:
        selected.discard(tkey)
    st.session_state.rs_selected_keys = selected
    if not selected:
        st.session_state.rs_confirming = False


pl = st.session_state.rs_active_pl

# --- View 1: Playlist Picker ---
if not pl:
    if render_page_header(
        ":material/delete_sweep: Remove Songs",
        caption="Pick a playlist or Liked Songs to browse newest-first and batch-remove tracks.",
        refresh_key="rs_picker_refresh_btn",
    ):
        with loading_task("Refreshing your playlists...", done_label="Playlists refreshed") as task:
            task.write("Fetching latest playlists from Spotify...")
            refresh_playlists(sp)
        queue_toast("Playlists refreshed!", icon="✅")
        st.rerun()

    picked = render_playlist_grid(
        playlists,
        key="rs_pick",
        action_label="Open",
        include_liked=True,
    )
    if picked:
        target_pl, _ = picked
        _load_playlist(target_pl, force_refresh=False)
        st.rerun()
    st.stop()


# --- View 2: Track Browser & Batch Remover ---
is_liked = bool(pl.get("is_liked"))

c_back, _, c_refresh = st.columns([2, 3, 1.5])
if c_back.button("← Back to Playlists", width="stretch", key="rs_back_btn"):
    st.session_state.rs_active_pl = None
    _reset_browser_state()
    st.rerun()
if c_refresh.button("↻ Refresh", width="stretch", key="rs_refresh_btn"):
    _load_playlist(pl, force_refresh=True)
    queue_toast(f"Refreshed '{pl['name']}'!", icon="✅")
    st.rerun()

st.title(pl["name"])

tracks: list[dict] = st.session_state.rs_tracks
total_tracks: int = st.session_state.rs_total
complete: bool = st.session_state.rs_complete
scanned_rel = format_relative_time(st.session_state.rs_scanned_at)

if not tracks:
    st.info("This playlist doesn't have any tracks.")
    st.stop()

if is_liked and not complete:
    subtitle = f"Loaded **{len(tracks):,}** of **{total_tracks:,}** Liked Songs (newest first)"
else:
    subtitle = f"**{pluralize(len(tracks), 'track')}** cached"
if scanned_rel:
    subtitle += f"  •  Last synced {scanned_rel}"
st.caption(subtitle)

# --- Search & Sort Controls ---
c_search, c_sort = st.columns([3, 1.4], vertical_alignment="center")
with c_search:
    query = st.text_input(
        "Filter songs",
        key="rs_search",
        placeholder="Filter by title, artist, or album...",
        label_visibility="collapsed",
    ).strip().lower()
with c_sort:
    sort_order = st.segmented_control(
        "Sort order",
        options=["Newest First", "Oldest First"],
        key="rs_sort",
        label_visibility="collapsed",
    ) or "Newest First"

ordered = tracks if sort_order == "Newest First" else list(reversed(tracks))

if query:
    filtered = [
        t for t in ordered
        if query in t["name"].lower()
        or query in t["artist"].lower()
        or query in t["album"].lower()
    ]
else:
    filtered = ordered

# Resolve currently selected track dicts (preserving across search/sort/pagination)
selected_keys: set[str] = st.session_state.rs_selected_keys
track_by_key = {_track_key(t): t for t in tracks}
valid_selected_keys = selected_keys & set(track_by_key.keys())
if len(valid_selected_keys) != len(selected_keys):
    st.session_state.rs_selected_keys = valid_selected_keys
    selected_keys = valid_selected_keys

to_delete = [track_by_key[k] for k in track_by_key if k in selected_keys]

# --- Top Selection & Action Bar ---
if to_delete:
    c_count, c_clear, c_remove = st.columns([2.4, 1.3, 1.8], vertical_alignment="center")
    c_count.markdown(f"**{pluralize(len(to_delete), 'song')} selected**")
    if c_clear.button("Clear Selection", width="stretch", key="rs_clear_top_btn"):
        _clear_selection_widgets()
        st.rerun()
    if not st.session_state.rs_confirming:
        if c_remove.button(
            f"Remove {pluralize(len(to_delete), 'Song')}",
            type="primary",
            width="stretch",
            key="rs_remove_top_btn",
        ):
            st.session_state.rs_confirming = True
            st.rerun()
else:
    st.caption("Select songs below to batch-remove them.")

# --- Confirmation Card ---
if st.session_state.rs_confirming and to_delete:
    confirm_label = "Remove Song" if len(to_delete) == 1 else "Remove Songs"
    if render_confirmation_card(
        state_key="rs_confirming",
        warning_text=f"Remove **{pluralize(len(to_delete), 'song')}** from **{pl['name']}**?",
        confirm_label=confirm_label,
        key_prefix="rs",
        details_fn=lambda: [
            st.markdown(f"- **{t['name']}** — {t['artist']} ({t['album']})")
            for t in to_delete
        ],
    ):
        # Only pass all_tracks when a regular playlist has duplicate copies of a selected URI
        # and the user didn't select every copy (avoids unnecessary re-insert API calls otherwise).
        uri_counts = Counter(t["uri"] for t in tracks)
        sel_uri_counts = Counter(t["uri"] for t in to_delete)
        needs_safe_dedupe = (
            not is_liked
            and any(uri_counts[u] > sel_uri_counts[u] for u in sel_uri_counts)
        )

        with loading_task(
            f"Removing {pluralize(len(to_delete), 'song')}...",
            done_label="Songs removed!",
            expanded=True,
        ):
            remove_tracks(
                sp,
                pl,
                to_delete,
                all_tracks=tracks if needs_safe_dedupe else None,
            )

        deleted_keys = {_track_key(t) for t in to_delete}
        remaining = [t for t in tracks if _track_key(t) not in deleted_keys]
        new_total = max(0, total_tracks - len(to_delete))
        scanned_at = save_cached_tracks(
            pl["id"],
            remaining,
            total=new_total,
            complete=complete,
        )
        st.session_state.rs_tracks = remaining
        st.session_state.rs_total = new_total
        st.session_state.rs_scanned_at = scanned_at
        _clear_selection_widgets()
        queue_toast(
            f"Removed {pluralize(len(to_delete), 'song')} from '{pl['name']}'",
            icon="✅",
        )
        st.rerun()

# --- Track List ---
visible_limit: int = st.session_state.rs_visible_count
visible_tracks = filtered[:visible_limit]

if not visible_tracks:
    st.info("No loaded songs match your filter.")
else:
    with st.container(border=True):
        for t in visible_tracks:
            tkey = _track_key(t)
            cb_key = f"rs_cb_{pl['id']}_{t['pos']}_{t['uri']}"
            if cb_key not in st.session_state:
                st.session_state[cb_key] = tkey in selected_keys
            st.checkbox(
                f"**{t['name']}** — {t['artist']}",
                key=cb_key,
                on_change=_toggle_track,
                args=(tkey, cb_key),
            )
            meta_parts = [t["album"]]
            if t.get("added_at"):
                meta_parts.append(f"Added {t['added_at']}")
            if t.get("duration"):
                meta_parts.append(t["duration"])
            st.caption("  •  ".join(meta_parts))

# --- Load More & Bottom Action ---
has_more_in_memory = len(filtered) > visible_limit
has_more_on_spotify = is_liked and not complete and len(tracks) < total_tracks

if has_more_in_memory or (has_more_on_spotify and not query):
    shown = len(visible_tracks)
    denom = len(filtered) if query or complete else total_tracks
    if st.button(
        f"Load {PAGE_SIZE} More ({shown:,} of {denom:,} shown)",
        width="stretch",
        key="rs_load_more_btn",
    ):
        next_limit = visible_limit + PAGE_SIZE
        if is_liked and not complete and next_limit > len(tracks):
            _load_more_liked(pl)
        st.session_state.rs_visible_count = next_limit
        st.rerun()
elif query and has_more_on_spotify:
    if st.button(
        f"Load {PAGE_SIZE} More Liked Songs to Search ({len(tracks):,} of {total_tracks:,} loaded)",
        width="stretch",
        key="rs_load_more_search_btn",
    ):
        _load_more_liked(pl)
        st.session_state.rs_visible_count = len(st.session_state.rs_tracks)
        st.rerun()

if to_delete and not st.session_state.rs_confirming:
    st.divider()
    if st.button(
        f"Remove {pluralize(len(to_delete), 'Song')}",
        type="primary",
        width="stretch",
        key="rs_remove_bottom_btn",
    ):
        st.session_state.rs_confirming = True
        st.rerun()
