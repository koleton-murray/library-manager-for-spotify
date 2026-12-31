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
from core.tracks import fetch_any_tracks
from core.ui import pluralize, render_confirmation_card

SCAN_TYPE = "unavail"

sp = get_spotify_client()
playlists = ensure_playlists(sp)

for key, default in (
    ("unavail_active_pl", None),
    ("unavail_total", 0),
    ("unavail_tracks", []),
    ("unavail_scanned_at", None),
    ("unavail_confirming", False),
    ("unavail_pending_scan", None),
):
    if key not in st.session_state:
        st.session_state[key] = default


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
    render_scanner_picker(
        playlists,
        scan_type=SCAN_TYPE,
        grid_key="ua",
        title=":material/music_off: Remove Unavailable Songs",
        caption=(
            "Scan any playlist for grayed-out, delisted, or region-restricted "
            "tracks so you can clear them out in one click."
        ),
        pending_key="unavail_pending_scan",
        on_scan=lambda target, is_rescan: select_playlist(target, force_rescan=is_rescan),
    )

render_scanner_nav(
    pl,
    active_key="unavail_active_pl",
    confirm_key="unavail_confirming",
    on_rescan=lambda target: select_playlist(target, force_rescan=True),
)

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
    render_scanner_action_row(
        pl,
        to_delete,
        scan_type=SCAN_TYPE,
        active_key="unavail_active_pl",
        confirm_key="unavail_confirming",
        key_prefix="unavail",
    )
else:
    confirm_label = "Remove Track" if len(to_delete) == 1 else "Remove Tracks"
    if render_confirmation_card(
        state_key="unavail_confirming",
        warning_text=f"Remove **{pluralize(len(to_delete), 'unavailable track')}** from **{pl['name']}**?",
        confirm_label=confirm_label,
        key_prefix="unavail",
        details_fn=lambda: [st.markdown(f"- **{t['name']}** — {t['artist']} ({t['album']})") for t in to_delete],
    ):
        with loading_task(
            f"Removing {pluralize(len(to_delete), 'unavailable track')}...",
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
        queue_toast(f"Removed {pluralize(len(to_delete), 'unavailable track')} from '{pl['name']}'", icon="✅")
        st.rerun()
