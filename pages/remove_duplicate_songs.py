import streamlit as st
from core.auth import get_spotify_client
from core.library import ensure_playlists, remove_tracks
from core.loading import loading_task, queue_toast
from core.playlist_grid import render_playlist_grid
from core.tracks import fetch_any_tracks, find_duplicate_groups

sp = get_spotify_client()
playlists = ensure_playlists(sp)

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


def select_playlist(pl):
    st.session_state.dedup_active_pl = pl
    st.session_state.dedup_confirming = False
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
        if not dups:
            st.session_state.dedup_scanned[pl["id"]] = "clean"


pl = st.session_state.dedup_active_pl

if not pl:
    st.title("✨ Remove Duplicate Songs")
    st.caption(
        "Find exact duplicates and similar versions (remasters, singles, deluxe editions) "
        "in any playlist, and safely remove the ones you don't need."
    )
    picked = render_playlist_grid(
        playlists,
        key="dd",
        scanned_map=st.session_state.dedup_scanned,
    )
    if picked:
        select_playlist(picked)
        st.rerun()
    st.stop()

if st.button("← All Playlists"):
    st.session_state.dedup_active_pl = None
    st.session_state.dedup_confirming = False
    st.rerun()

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
        queue_toast(f"Marked '{pl['name']}' as reviewed", icon="✅")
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
                    st.session_state.dedup_tracks = refreshed
                    st.session_state.dedup_dups = find_duplicate_groups(refreshed)

                st.session_state.dedup_scanned[pl["id"]] = f"removed {len(to_delete)}"
                st.session_state.dedup_confirming = False
                queue_toast(f"Removed {len(to_delete)} track(s) from '{pl['name']}'", icon="✅")
                st.rerun()
        with c2:
            if st.button("Cancel", width="stretch"):
                st.session_state.dedup_confirming = False
                st.rerun()
