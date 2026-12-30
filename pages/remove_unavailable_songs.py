import streamlit as st
from core.auth import get_spotify_client
from core.library import ensure_playlists, remove_tracks
from core.loading import loading_task, queue_toast
from core.playlist_grid import render_playlist_grid
from core.tracks import fetch_any_tracks

sp = get_spotify_client()
playlists = ensure_playlists(sp)

if "unavail_scanned" not in st.session_state:
    st.session_state.unavail_scanned = {}
if "unavail_active_pl" not in st.session_state:
    st.session_state.unavail_active_pl = None
if "unavail_total" not in st.session_state:
    st.session_state.unavail_total = 0
if "unavail_tracks" not in st.session_state:
    st.session_state.unavail_tracks = []
if "unavail_confirming" not in st.session_state:
    st.session_state.unavail_confirming = False


def scan_playlist(pl):
    tracks, _ = fetch_any_tracks(sp, pl, market="from_token")
    unavailable = [t for t in tracks if t["is_playable"] is False or t["restrictions"]]
    unavailable.sort(key=lambda t: t["name"].lower())
    return len(tracks), unavailable


def select_playlist(pl):
    st.session_state.unavail_active_pl = pl
    st.session_state.unavail_confirming = False
    with loading_task(
        f"Scanning '{pl['name']}'...",
        done_label=f"Scanned '{pl['name']}'",
        expanded=True,
    ) as task:
        task.write("Fetching tracks and checking availability...")
        total, unavailable = scan_playlist(pl)
        st.session_state.unavail_total = total
        st.session_state.unavail_tracks = unavailable
        if not unavailable:
            st.session_state.unavail_scanned[pl["id"]] = "clean"


pl = st.session_state.unavail_active_pl

if not pl:
    st.title("🚫 Remove Unavailable Songs")
    st.caption(
        "Scan any playlist for grayed-out, delisted, or region-restricted "
        "tracks so you can clear them out in one click."
    )
    picked = render_playlist_grid(
        playlists,
        key="ua",
        scanned_map=st.session_state.unavail_scanned,
    )
    if picked:
        select_playlist(picked)
        st.rerun()
    st.stop()

if st.button("← All Playlists"):
    st.session_state.unavail_active_pl = None
    st.session_state.unavail_confirming = False
    st.rerun()

st.title(pl["name"])
total_checked = st.session_state.unavail_total
unavailable = st.session_state.unavail_tracks
is_liked = pl.get("is_liked", False)

if not unavailable:
    st.success(f"No unavailable tracks found ({total_checked} tracks checked).")
    st.stop()

st.caption(f"Found **{len(unavailable)}** unavailable track(s) across {total_checked} tracks. Uncheck any you want to keep.")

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
col1, col2 = st.columns([2, 1])
with col1:
    if to_delete:
        if st.button(f"Review & Remove {len(to_delete)} Track(s)", type="primary", width="stretch"):
            st.session_state.unavail_confirming = True
    else:
        st.button("Select tracks above to remove", disabled=True, width="stretch")
with col2:
    if st.button("Mark as Reviewed", width="stretch"):
        st.session_state.unavail_scanned[pl["id"]] = "reviewed"
        st.session_state.unavail_active_pl = None
        st.session_state.unavail_confirming = False
        queue_toast(f"Marked '{pl['name']}' as reviewed", icon="✓")
        st.rerun()

if st.session_state.unavail_confirming and to_delete:
    with st.container(border=True):
        st.warning(f"Confirm removing **{len(to_delete)} unavailable track(s)** from **{pl['name']}**:")
        for t in to_delete:
            st.markdown(f"- **{t['name']}** — {t['artist']} ({t['album']})")

        c1, c2 = st.columns(2)
        with c1:
            if st.button("✓ Yes, Remove Them", type="primary", width="stretch"):
                with loading_task(
                    f"Removing {len(to_delete)} unavailable track(s)...",
                    done_label="Tracks removed!",
                    expanded=True,
                ) as task:
                    remove_tracks(sp, pl, to_delete)
                    task.write("Refreshing playlist...")
                    st.session_state.unavail_total, st.session_state.unavail_tracks = scan_playlist(pl)

                st.session_state.unavail_scanned[pl["id"]] = f"removed {len(to_delete)}"
                st.session_state.unavail_confirming = False
                queue_toast(f"Removed {len(to_delete)} unavailable track(s) from '{pl['name']}'", icon="✅")
                st.rerun()
        with c2:
            if st.button("Cancel", width="stretch"):
                st.session_state.unavail_confirming = False
                st.rerun()
