import streamlit as st
from core.auth import get_spotify_client
from core.library import ensure_playlists, remove_tracks, update_playlist_count
from core.loading import loading_task, queue_toast
from core.scan_cache import (
    format_relative_time,
    get_cached_scan,
    save_scan_result,
)
from core.scanner import (
    render_scanner_action_row,
    render_scanner_nav,
    render_scanner_picker,
)
from core.tracks import fetch_any_tracks, find_duplicate_groups
from core.ui import pluralize, render_confirmation_card

SCAN_TYPE = "dedup"

sp = get_spotify_client()
playlists = ensure_playlists(sp)

for key, default in (
    ("dedup_active_pl", None),
    ("dedup_tracks", []),
    ("dedup_dups", []),
    ("dedup_scanned_at", None),
    ("dedup_confirming", False),
    ("dedup_pending_scan", None),
):
    if key not in st.session_state:
        st.session_state[key] = default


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

        status = "clean" if not dups else pluralize(len(dups), "duplicate group")
        slim_tracks = [{"pos": t["pos"], "uri": t["uri"]} for t in tracks]
        save_scan_result(
            SCAN_TYPE,
            pl["id"],
            status=status,
            track_count=len(tracks),
            results={"tracks": slim_tracks, "duplicates": dups},
        )
        saved = get_cached_scan(SCAN_TYPE, pl["id"])
        st.session_state.dedup_scanned_at = (saved or {}).get("scanned_at")


pl = st.session_state.dedup_active_pl

if not pl:
    render_scanner_picker(
        playlists,
        scan_type=SCAN_TYPE,
        grid_key="dd",
        title=":material/filter_none: Remove Duplicate Songs",
        caption=(
            "Find exact duplicates and similar versions (remasters, singles, deluxe editions) "
            "in any playlist, and safely remove the ones you don't need."
        ),
        pending_key="dedup_pending_scan",
        on_scan=lambda target, is_rescan: select_playlist(target, force_rescan=is_rescan),
    )

render_scanner_nav(
    pl,
    active_key="dedup_active_pl",
    confirm_key="dedup_confirming",
    on_rescan=lambda target: select_playlist(target, force_rescan=True),
)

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
    render_scanner_action_row(
        pl,
        to_delete,
        scan_type=SCAN_TYPE,
        active_key="dedup_active_pl",
        confirm_key="dedup_confirming",
        key_prefix="dedup",
    )
else:
    def _render_delete_list():
        for t in to_delete:
            extra = "" if is_liked else f" — Track #{t['pos'] + 1}"
            st.markdown(f"- **{t['name']}** ({t['album']}){extra}")

    confirm_label = "Remove Track" if len(to_delete) == 1 else "Remove Tracks"
    if render_confirmation_card(
        state_key="dedup_confirming",
        warning_text=f"Remove **{pluralize(len(to_delete), 'track')}** from **{pl['name']}**?",
        confirm_label=confirm_label,
        key_prefix="dedup",
        details_fn=_render_delete_list,
    ):
        with loading_task(
            f"Removing {pluralize(len(to_delete), 'track')}...",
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
        slim_refreshed = [{"pos": t["pos"], "uri": t["uri"]} for t in refreshed]
        save_scan_result(
            SCAN_TYPE,
            pl["id"],
            status=f"removed {len(to_delete)}",
            track_count=len(refreshed),
            results={"tracks": slim_refreshed, "duplicates": refreshed_dups},
        )
        saved = get_cached_scan(SCAN_TYPE, pl["id"])
        st.session_state.dedup_scanned_at = (saved or {}).get("scanned_at")
        st.session_state.dedup_confirming = False
        queue_toast(f"Removed {pluralize(len(to_delete), 'track')} from '{pl['name']}'", icon="✅")
        st.rerun()
