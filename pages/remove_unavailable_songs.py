import streamlit as st
from core.auth import get_spotify_client
from core.playlist_grid import render_playlist_grid
from core.tracks import (
    fetch_editable_playlists,
    fetch_liked_tracks,
    fetch_playlist_tracks,
)

sp = get_spotify_client()

if "playlists" not in st.session_state:
    with st.spinner("Loading your editable playlists..."):
        st.session_state.playlists = fetch_editable_playlists(sp)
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
    if pl.get("is_liked"):
        tracks = fetch_liked_tracks(sp, market="from_token")
    else:
        tracks, _ = fetch_playlist_tracks(sp, pl["id"], market="from_token")
    unavailable = [t for t in tracks if t["is_playable"] is False or t["restrictions"]]
    unavailable.sort(key=lambda t: t["name"].lower())
    return len(tracks), unavailable


def select_playlist(pl):
    st.session_state.unavail_active_pl = pl
    st.session_state.unavail_confirming = False
    with st.spinner(f"Scanning '{pl['name']}' for unavailable tracks..."):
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
        st.session_state.playlists,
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
        st.rerun()

if st.session_state.unavail_confirming and to_delete:
    with st.container(border=True):
        st.warning(f"Confirm removing **{len(to_delete)} unavailable track(s)** from **{pl['name']}**:")
        for t in to_delete:
            st.markdown(f"- **{t['name']}** — {t['artist']} ({t['album']})")

        c1, c2 = st.columns(2)
        with c1:
            if st.button("✓ Yes, Remove Them", type="primary", width="stretch"):
                with st.spinner("Updating Spotify..."):
                    if is_liked:
                        ids = list(dict.fromkeys(t["id"] for t in to_delete if t["id"]))
                        for i in range(0, len(ids), 50):
                            sp.current_user_saved_tracks_delete(tracks=ids[i:i + 50])
                    else:
                        uris = list(dict.fromkeys(t["uri"] for t in to_delete))
                        for i in range(0, len(uris), 100):
                            sp.playlist_remove_all_occurrences_of_items(pl["id"], uris[i:i + 100])

                st.session_state.unavail_scanned[pl["id"]] = f"removed {len(to_delete)}"
                st.session_state.unavail_confirming = False
                st.session_state.unavail_total, st.session_state.unavail_tracks = scan_playlist(pl)
                st.rerun()
        with c2:
            if st.button("Cancel", width="stretch"):
                st.session_state.unavail_confirming = False
                st.rerun()
