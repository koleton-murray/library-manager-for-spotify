import streamlit as st
from core.auth import get_spotify_client
from core.tracks import (
    fetch_editable_playlists,
    fetch_liked_tracks,
    fetch_playlist_tracks,
    find_duplicate_groups,
    get_playlist_count,
    remove_playlist_tracks_safely,
)

sp = get_spotify_client()

LIKED_SONGS_PL = {
    "id": "__liked_songs__",
    "name": "❤️ Liked Songs",
    "is_liked": True,
}

if "playlists" not in st.session_state:
    with st.spinner("Loading your editable playlists..."):
        st.session_state.playlists = fetch_editable_playlists(sp)
if "dedup_scanned" not in st.session_state:
    st.session_state.dedup_scanned = {}
if "dedup_active_pl" not in st.session_state:
    st.session_state.dedup_active_pl = None
if "dedup_tracks" not in st.session_state:
    st.session_state.dedup_tracks = []
if "dedup_dups" not in st.session_state:
    st.session_state.dedup_dups = []
if "dedup_confirming" not in st.session_state:
    st.session_state.dedup_confirming = False

def scan_playlist(pl):
    if pl.get("is_liked"):
        return fetch_liked_tracks(sp)
    tracks, _ = fetch_playlist_tracks(sp, pl["id"])
    return tracks

def select_playlist(pl):
    st.session_state.dedup_active_pl = pl
    st.session_state.dedup_confirming = False
    with st.spinner(f"Scanning '{pl['name']}'..."):
        tracks = scan_playlist(pl)
        dups = find_duplicate_groups(tracks)
        st.session_state.dedup_tracks = tracks
        st.session_state.dedup_dups = dups
        if not dups:
            st.session_state.dedup_scanned[pl["id"]] = "clean"

all_playlists = [LIKED_SONGS_PL] + st.session_state.playlists

with st.sidebar:
    st.subheader("Pick a Playlist")
    unscanned = [p for p in all_playlists if p["id"] not in st.session_state.dedup_scanned]
    done = [p for p in all_playlists if p["id"] in st.session_state.dedup_scanned]

    if unscanned:
        st.caption(f"TO SCAN ({len(unscanned)})")
        for pl in unscanned:
            is_active = st.session_state.dedup_active_pl and st.session_state.dedup_active_pl["id"] == pl["id"]
            label = pl["name"] if pl.get("is_liked") else f"{pl['name']} ({get_playlist_count(pl)})"
            if st.button(
                label,
                key=f"dd_pl_{pl['id']}",
                type="primary" if is_active else "secondary",
                width="stretch",
            ):
                select_playlist(pl)
                st.rerun()
    else:
        st.success("All playlists scanned!")

    if done:
        st.divider()
        st.caption(f"ALREADY SCANNED ({len(done)})")
        for pl in done:
            status = st.session_state.dedup_scanned[pl["id"]]
            if st.button(f"✓ {pl['name']} — {status}", key=f"dd_done_{pl['id']}", width="stretch"):
                select_playlist(pl)
                st.rerun()

pl = st.session_state.dedup_active_pl
if not pl:
    st.title("✨ Remove Duplicate Songs")
    st.caption(
        "Find exact duplicates and similar versions (remasters, singles, deluxe editions) "
        "in any playlist, and safely remove the ones you don't need."
    )
    st.info("Pick any playlist from the sidebar to scan.")
    st.stop()

st.title(pl["name"])
tracks = st.session_state.dedup_tracks
duplicates = st.session_state.dedup_dups
is_liked = pl.get("is_liked", False)

if not duplicates:
    st.success(f"No potential duplicates found ({len(tracks)} tracks checked).")
    st.stop()

st.caption(f"Found **{len(duplicates)}** potential duplicate group(s) across {len(tracks)} tracks. Check tracks to **remove**.")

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
col1, col2 = st.columns([2, 1])
with col1:
    if to_delete:
        if st.button(f"Review & Remove {len(to_delete)} Track(s)", type="primary", width="stretch"):
            st.session_state.dedup_confirming = True
    else:
        st.button("Select tracks above to remove", disabled=True, width="stretch")
with col2:
    if st.button("Mark as Reviewed", width="stretch"):
        st.session_state.dedup_scanned[pl["id"]] = "reviewed"
        st.session_state.dedup_active_pl = None
        st.session_state.dedup_confirming = False
        st.rerun()

if st.session_state.dedup_confirming and to_delete:
    with st.container(border=True):
        st.warning(f"Confirm removing **{len(to_delete)} track(s)** from **{pl['name']}**:")
        for t in to_delete:
            extra = "" if is_liked else f" — Track #{t['pos'] + 1}"
            st.markdown(f"- **{t['name']}** ({t['album']}){extra}")

        c1, c2 = st.columns(2)
        with c1:
            if st.button("✓ Yes, Remove Them", type="primary", width="stretch"):
                with st.spinner("Updating Spotify..."):
                    if is_liked:
                        ids = list(dict.fromkeys(t["id"] for t in to_delete if t["id"]))
                        for i in range(0, len(ids), 50):
                            sp.current_user_saved_tracks_delete(tracks=ids[i:i + 50])
                    else:
                        remove_playlist_tracks_safely(sp, pl["id"], tracks, to_delete)

                st.session_state.dedup_scanned[pl["id"]] = f"removed {len(to_delete)}"
                st.session_state.dedup_confirming = False
                st.session_state.dedup_tracks = scan_playlist(pl)
                st.session_state.dedup_dups = find_duplicate_groups(st.session_state.dedup_tracks)
                st.rerun()
        with c2:
            if st.button("Cancel", width="stretch"):
                st.session_state.dedup_confirming = False
                st.rerun()
