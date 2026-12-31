from typing import Callable
import streamlit as st

from core.loading import queue_toast
from core.playlist_grid import render_playlist_grid
from core.scan_cache import get_recent_scans, update_scan_status
from core.ui import pluralize


def render_scanner_picker(
    playlists: list[dict],
    *,
    scan_type: str,
    grid_key: str,
    title: str,
    caption: str,
    pending_key: str,
    on_scan: Callable[[dict, bool], None],
) -> None:
    """Render the playlist picker grid and execute any queued scan before stopping."""
    st.title(title)
    st.caption(caption)

    status_slot = st.empty()
    pending = st.session_state.get(pending_key)
    scanning_id = pending[0]["id"] if pending else None

    def _queue_scan(pl: dict, is_rescan: bool) -> None:
        st.session_state[pending_key] = (pl, is_rescan)

    recent_scans = get_recent_scans(scan_type)
    render_playlist_grid(
        playlists,
        key=grid_key,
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
                on_scan(pending_pl, is_rescan)
        finally:
            st.session_state[pending_key] = None
        st.rerun()

    st.stop()


def render_scanner_nav(
    pl: dict,
    *,
    active_key: str,
    confirm_key: str,
    on_rescan: Callable[[dict], None],
) -> None:
    """Render the top navigation bar (All Playlists / Rescan) on a scanned playlist."""
    nav_left, nav_right = st.columns([4, 1], vertical_alignment="center")
    with nav_left:
        if st.button("← All Playlists"):
            st.session_state[active_key] = None
            st.session_state[confirm_key] = False
            st.rerun()
    with nav_right:
        if st.button("↻ Rescan", width="stretch"):
            on_rescan(pl)
            queue_toast(f"Rescanned '{pl['name']}'", icon="🔄")
            st.rerun()


def render_scanner_action_row(
    pl: dict,
    to_delete: list[dict],
    *,
    scan_type: str,
    active_key: str,
    confirm_key: str,
    key_prefix: str,
) -> None:
    """Render the standard Mark as Reviewed (left) + Remove Tracks (right) action row."""
    col_secondary, col_primary = st.columns([1, 2])
    with col_secondary:
        if st.button("Mark as Reviewed", width="stretch", key=f"{key_prefix}_reviewed_btn"):
            update_scan_status(scan_type, pl["id"], "reviewed")
            st.session_state[active_key] = None
            st.session_state[confirm_key] = False
            queue_toast(f"Marked '{pl['name']}' as reviewed", icon="✅")
            st.rerun()
    with col_primary:
        if to_delete:
            if st.button(
                f"Remove {pluralize(len(to_delete), 'Track')}",
                type="primary",
                width="stretch",
                key=f"{key_prefix}_start_btn",
            ):
                st.session_state[confirm_key] = True
                st.rerun()
        else:
            st.button(
                "Select tracks above to remove",
                disabled=True,
                width="stretch",
                key=f"{key_prefix}_disabled_btn",
            )
