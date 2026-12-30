import streamlit as st
from core.auth import get_spotify_client
from core.library import ensure_playlists, remove_tracks, update_playlist_count
from core.loading import loading_task, queue_toast
from core.playlist_grid import render_playlist_grid
from core.scan_cache import (
    format_relative_time,
    get_cached_scan,
    get_recent_scans,
    save_scan_result,
    update_scan_status,
)
from core.tracks import fetch_any_tracks, find_duplicate_groups

SCAN_TYPE = "dedup"

sp = get_spotify_client()
playlists = ensure_playlists(sp)

if "dedup_active_pl" not in st.session_state:
    st.session_state.dedup_active_pl = None
if "dedup_tracks" not in st.session_state:
    st.session_state.dedup_tracks = []
if "dedup_dups" not in st.session_state:
    st.session_state.dedup_dups = []
if "dedup_scanned_at" not in st.session_state:
    st.session_state.dedup_scanned_at = None
if "dedup_confirming" not in st.session_state:
    st.session_state.dedup_confirming = False
if "dedup_pending_scan" not in st.session_state:
    st.session_state.dedup_pending_scan = None


def _queue_scan(pl: dict, is_rescan: bool) -> None:
    st.session_state.dedup_pending_scan = (pl, is_rescan)


def select_playlist(pl: dict, *, force_rescan: bool = False) -> None:
    st.session_state.dedup_active_pl = pl
    st.session_state.dedup_confirming = False

    if not force_rescan:
        cached = get_cached_scan(SCAN_TYPE, pl["id"])
        cached_results = (cached or {}).get("results") or {}
        if cached and "tracks" in cached_results and "duplicates" in cached_results:
            st.session_state.dedup_tracks = cached_results["tracks"]
            st.session_state.dedup_dups = cached_results["duplicates"]
            st.session_state.dedup_scanned_at = cached.get("scanned_at")
            return

    with loading_task(
        f"Scanning '{pl['name']}'...",
        done_label=f"Scanned '{pl['name']}'",
        expanded=True,
    ) as task:
        task.write("Fetching tracks from Spotify...")
        tracks, _ = fetch_any_tracks(sp, pl)
        task.write(f"Analyzing {len(tracks):,} tracks for duplicates...")
        dups = find_duplicate_groups(tracks)
        st.session_state.dedup_tracks = tracks
        st.session_state.dedup_dups = dups

        status = "clean" if not dups else f"{len(dups)} duplicate group{'s' if len(dups) != 1 else ''}"
        save_scan_result(
            SCAN_TYPE,
            pl["id"],
            status=status,
            track_count=len(tracks),
            results={"tracks": tracks, "duplicates": dups},
        )
        saved = get_cached_scan(SCAN_TYPE, pl["id"])
        st.session_state.dedup_scanned_at = (saved or {}).get("scanned_at")


pl = st.session_state.dedup_active_pl

if not pl:
    st.title(":material/filter_none: Remove Duplicate Songs")
    st.caption(
        "Find exact duplicates and similar versions (remasters, singles, deluxe editions) "
        "in any playlist, and safely remove the ones you don't need."
    )

    status_slot = st.empty()
    pending = st.session_state.dedup_pending_scan
    scanning_id = pending[0]["id"] if pending else None

    recent_scans = get_recent_scans(SCAN_TYPE)
    render_playlist_grid(
        playlists,
        key="dd",
        action_label="Scan",
        rescan_label="Rescan",
        scanned_map=recent_scans,
        include_liked=True,
        scanning_id=scanning_id,
        on_action_click=_queue_scan,
        hide_scanned_in_expander=True,
    )

    if pending:
        pending_pl, is_rescan = pending
        try:
            with status_slot.container():
                select_playlist(pending_pl, force_rescan=is_rescan)
        finally:
            st.session_state.dedup_pending_scan = None
        st.rerun()

    st.stop()

nav_left, nav_right = st.columns([4, 1], vertical_alignment="center")
with nav_left:
    if st.button("← All Playlists"):
        st.session_state.dedup_active_pl = None
        st.session_state.dedup_confirming = False
        st.rerun()
with nav_right:
    if st.button("↻ Rescan", width="stretch"):
        select_playlist(pl, force_rescan=True)
        queue_toast(f"Rescanned '{pl['name']}'", icon="🔄")
        st.rerun()

st.title(pl["name"])
tracks = st.session_state.dedup_tracks
duplicates = st.session_state.dedup_dups
is_liked = pl.get("is_liked", False)
scanned_rel = format_relative_time(st.session_state.dedup_scanned_at)

if not duplicates:
    msg = f"No potential duplicates found ({len(tracks)} tracks checked)."
    if scanned_rel:
        msg += f" Last scanned {scanned_rel}."
    st.success(msg)
    st.stop()

caption = f"Found **{len(duplicates)}** potential duplicate group(s) across {len(tracks)} tracks. Check tracks to **remove**."
if scanned_rel:
    caption += f"  •  Last scanned {scanned_rel}"
st.caption(caption)

to_delete = []
for i, group in enumerate(duplicates, 1):
    with st.container(border=True):
        st.markdown(f"**Group {i} of {len(duplicates)}**")
        for t in group:
            label = f"**{t['name']}** — {t['artist']} ({t['duration']})"
            if st.checkbox(label, key=f"dd_del_{pl['id']}_{t['pos']}"):
                to_delete.append(t)
            meta = f"Album: {t['album']} ({t['release_date']})  •  Added: {t['added_at']}"
            if not is_liked:
                meta += f"  •  Track #{t['pos'] + 1}"
            st.caption(meta)

st.divider()
if not st.session_state.dedup_confirming or not to_delete:
    col_secondary, col_primary = st.columns([1, 2])
    with col_secondary:
        if st.button("Mark as Reviewed", width="stretch", key="dedup_reviewed_btn"):
            update_scan_status(SCAN_TYPE, pl["id"], "reviewed")
            st.session_state.dedup_active_pl = None
            st.session_state.dedup_confirming = False
            queue_toast(f"Marked '{pl['name']}' as reviewed", icon="✅")
            st.rerun()
    with col_primary:
        if to_delete:
            if st.button(
                f"Remove {len(to_delete)} {'Track' if len(to_delete) == 1 else 'Tracks'}",
                type="primary",
                width="stretch",
                key="dedup_start_btn",
            ):
                st.session_state.dedup_confirming = True
                st.rerun()
        else:
            st.button("Select tracks above to remove", disabled=True, width="stretch", key="dedup_disabled_btn")
else:
    with st.container(border=True):
        st.warning(f"Remove **{len(to_delete)} track(s)** from **{pl['name']}**?")
        for t in to_delete:
            extra = "" if is_liked else f" — Track #{t['pos'] + 1}"
            st.markdown(f"- **{t['name']}** ({t['album']}){extra}")

        c_cancel, c_confirm = st.columns(2)
        with c_cancel:
            if st.button("Cancel", width="stretch", key="dedup_cancel_btn"):
                st.session_state.dedup_confirming = False
                st.rerun()
        with c_confirm:
            confirm_label = "Remove Track" if len(to_delete) == 1 else "Remove Tracks"
            if st.button(confirm_label, type="primary", width="stretch", key="dedup_confirm_btn"):
                with loading_task(
                    f"Removing {len(to_delete)} track(s)...",
                    done_label="Tracks removed!",
                    expanded=True,
                ) as task:
                    if not is_liked:
                        task.write(f"Updating '{pl['name']}' on Spotify...")
                    remove_tracks(sp, pl, to_delete, all_tracks=tracks)

                    task.write("Refreshing playlist...")
                    refreshed, _ = fetch_any_tracks(sp, pl)
                    refreshed_dups = find_duplicate_groups(refreshed)
                    st.session_state.dedup_tracks = refreshed
                    st.session_state.dedup_dups = refreshed_dups

                update_playlist_count(pl, new_total=len(refreshed), invalidate_scans=False)
                save_scan_result(
                    SCAN_TYPE,
                    pl["id"],
                    status=f"removed {len(to_delete)}",
                    track_count=len(refreshed),
                    results={"tracks": refreshed, "duplicates": refreshed_dups},
                )
                saved = get_cached_scan(SCAN_TYPE, pl["id"])
                st.session_state.dedup_scanned_at = (saved or {}).get("scanned_at")
                st.session_state.dedup_confirming = False
                queue_toast(f"Removed {len(to_delete)} track(s) from '{pl['name']}'", icon="✅")
                st.rerun()
