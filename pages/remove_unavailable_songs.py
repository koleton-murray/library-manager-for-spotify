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
from core.tracks import fetch_any_tracks

SCAN_TYPE = "unavail"

sp = get_spotify_client()
playlists = ensure_playlists(sp)

if "unavail_active_pl" not in st.session_state:
    st.session_state.unavail_active_pl = None
if "unavail_total" not in st.session_state:
    st.session_state.unavail_total = 0
if "unavail_tracks" not in st.session_state:
    st.session_state.unavail_tracks = []
if "unavail_scanned_at" not in st.session_state:
    st.session_state.unavail_scanned_at = None
if "unavail_confirming" not in st.session_state:
    st.session_state.unavail_confirming = False
if "unavail_pending_scan" not in st.session_state:
    st.session_state.unavail_pending_scan = None


def _queue_scan(pl: dict, is_rescan: bool) -> None:
    st.session_state.unavail_pending_scan = (pl, is_rescan)


def scan_playlist(pl: dict):
    tracks, _ = fetch_any_tracks(sp, pl, market="from_token")
    unavailable = [t for t in tracks if t["is_playable"] is False or t["restrictions"]]
    unavailable.sort(key=lambda t: t["name"].lower())
    return len(tracks), unavailable


def select_playlist(pl: dict, *, force_rescan: bool = False) -> None:
    st.session_state.unavail_active_pl = pl
    st.session_state.unavail_confirming = False

    if not force_rescan:
        cached = get_cached_scan(SCAN_TYPE, pl["id"])
        cached_results = (cached or {}).get("results") or {}
        if cached and "total" in cached_results and "unavailable" in cached_results:
            st.session_state.unavail_total = cached_results["total"]
            st.session_state.unavail_tracks = cached_results["unavailable"]
            st.session_state.unavail_scanned_at = cached.get("scanned_at")
            return

    with loading_task(
        f"Scanning '{pl['name']}'...",
        done_label=f"Scanned '{pl['name']}'",
        expanded=True,
    ) as task:
        task.write("Fetching tracks and checking availability...")
        total, unavailable = scan_playlist(pl)
        st.session_state.unavail_total = total
        st.session_state.unavail_tracks = unavailable

        status = "clean" if not unavailable else f"{len(unavailable)} unavailable"
        save_scan_result(
            SCAN_TYPE,
            pl["id"],
            status=status,
            track_count=total,
            results={"total": total, "unavailable": unavailable},
        )
        saved = get_cached_scan(SCAN_TYPE, pl["id"])
        st.session_state.unavail_scanned_at = (saved or {}).get("scanned_at")


pl = st.session_state.unavail_active_pl

if not pl:
    st.title(":material/music_off: Remove Unavailable Songs")
    st.caption(
        "Scan any playlist for grayed-out, delisted, or region-restricted "
        "tracks so you can clear them out in one click."
    )

    status_slot = st.empty()
    pending = st.session_state.unavail_pending_scan
    scanning_id = pending[0]["id"] if pending else None

    recent_scans = get_recent_scans(SCAN_TYPE)
    render_playlist_grid(
        playlists,
        key="ua",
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
            st.session_state.unavail_pending_scan = None
        st.rerun()

    st.stop()

nav_left, nav_right = st.columns([4, 1], vertical_alignment="center")
with nav_left:
    if st.button("← All Playlists"):
        st.session_state.unavail_active_pl = None
        st.session_state.unavail_confirming = False
        st.rerun()
with nav_right:
    if st.button("↻ Rescan", width="stretch"):
        select_playlist(pl, force_rescan=True)
        queue_toast(f"Rescanned '{pl['name']}'", icon="🔄")
        st.rerun()

st.title(pl["name"])
total_checked = st.session_state.unavail_total
unavailable = st.session_state.unavail_tracks
is_liked = pl.get("is_liked", False)
scanned_rel = format_relative_time(st.session_state.unavail_scanned_at)

if not unavailable:
    msg = f"No unavailable tracks found ({total_checked} tracks checked)."
    if scanned_rel:
        msg += f" Last scanned {scanned_rel}."
    st.success(msg)
    st.stop()

caption = f"Found **{len(unavailable)}** unavailable track(s) across {total_checked} tracks. Uncheck any you want to keep."
if scanned_rel:
    caption += f"  •  Last scanned {scanned_rel}"
st.caption(caption)

to_delete = []
with st.container(border=True):
    for i, t in enumerate(unavailable):
        reason = (t["restrictions"] or {}).get("reason", "unavailable")
        label = f"**{t['name']}** — {t['artist']}  `{reason}`"
        if st.checkbox(label, value=True, key=f"ua_del_{pl['id']}_{t['pos']}_{i}"):
            to_delete.append(t)
        meta = f"Album: {t['album']} ({t['release_date']})"
        if not is_liked:
            meta += f"  •  Track #{t['pos'] + 1}"
        st.caption(meta)

st.divider()
if not st.session_state.unavail_confirming or not to_delete:
    col_secondary, col_primary = st.columns([1, 2])
    with col_secondary:
        if st.button("Mark as Reviewed", width="stretch", key="unavail_reviewed_btn"):
            update_scan_status(SCAN_TYPE, pl["id"], "reviewed")
            st.session_state.unavail_active_pl = None
            st.session_state.unavail_confirming = False
            queue_toast(f"Marked '{pl['name']}' as reviewed", icon="✅")
            st.rerun()
    with col_primary:
        if to_delete:
            if st.button(
                f"Remove {len(to_delete)} {'Track' if len(to_delete) == 1 else 'Tracks'}",
                type="primary",
                width="stretch",
                key="unavail_start_btn",
            ):
                st.session_state.unavail_confirming = True
                st.rerun()
        else:
            st.button("Select tracks above to remove", disabled=True, width="stretch", key="unavail_disabled_btn")
else:
    with st.container(border=True):
        st.warning(f"Remove **{len(to_delete)} unavailable track(s)** from **{pl['name']}**?")
        for t in to_delete:
            st.markdown(f"- **{t['name']}** — {t['artist']} ({t['album']})")

        c_cancel, c_confirm = st.columns(2)
        with c_cancel:
            if st.button("Cancel", width="stretch", key="unavail_cancel_btn"):
                st.session_state.unavail_confirming = False
                st.rerun()
        with c_confirm:
            confirm_label = "Remove Track" if len(to_delete) == 1 else "Remove Tracks"
            if st.button(confirm_label, type="primary", width="stretch", key="unavail_confirm_btn"):
                with loading_task(
                    f"Removing {len(to_delete)} unavailable track(s)...",
                    done_label="Tracks removed!",
                    expanded=True,
                ) as task:
                    remove_tracks(sp, pl, to_delete)
                    task.write("Refreshing playlist...")
                    refreshed_total, refreshed_unavail = scan_playlist(pl)
                    st.session_state.unavail_total = refreshed_total
                    st.session_state.unavail_tracks = refreshed_unavail

                update_playlist_count(pl, new_total=refreshed_total, invalidate_scans=False)
                save_scan_result(
                    SCAN_TYPE,
                    pl["id"],
                    status=f"removed {len(to_delete)}",
                    track_count=refreshed_total,
                    results={"total": refreshed_total, "unavailable": refreshed_unavail},
                )
                saved = get_cached_scan(SCAN_TYPE, pl["id"])
                st.session_state.unavail_scanned_at = (saved or {}).get("scanned_at")
                st.session_state.unavail_confirming = False
                queue_toast(f"Removed {len(to_delete)} unavailable track(s) from '{pl['name']}'", icon="✅")
                st.rerun()
