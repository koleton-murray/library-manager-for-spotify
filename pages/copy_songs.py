import streamlit as st
from core.auth import get_spotify_client
from core.loading import loading_task, queue_toast, run_in_batches
from core.tracks import (
    fetch_editable_playlists,
    fetch_liked_tracks,
    fetch_playlist_tracks,
    get_playlist_count,
)

sp = get_spotify_client()

LIKED_SONGS_PL = {
    "id": "__liked_songs__",
    "name": "❤️ Liked Songs",
    "is_liked": True,
}

st.title("📋 Copy Songs")
st.caption(
    "Copy all unique songs from one playlist into another. "
    "Exact duplicates are skipped automatically, and you can choose whether to include similar versions."
)

if "playlists" not in st.session_state:
    with loading_task("Loading your playlists...", done_label="Playlists loaded") as task:
        task.write("Fetching editable playlists from Spotify...")
        st.session_state.playlists = fetch_editable_playlists(sp)

playlists = st.session_state.playlists
if not playlists:
    st.info("No editable playlists found.")
    st.stop()

source_options = {"❤️ Liked Songs": LIKED_SONGS_PL}
dest_options = {}
for pl in playlists:
    label = f"{pl['name']} ({get_playlist_count(pl)} tracks)"
    source_options[label] = pl
    dest_options[label] = pl

col1, col2 = st.columns(2)
with col1:
    src_label = st.selectbox("Copy songs from", list(source_options.keys()), index=min(1, len(source_options) - 1))
with col2:
    dest_label = st.selectbox("Copy into", list(dest_options.keys()), index=0)

src_pl = source_options[src_label]
dest_pl = dest_options[dest_label]

if "copy_results" not in st.session_state:
    st.session_state.copy_results = None
if "copy_confirming" not in st.session_state:
    st.session_state.copy_confirming = False

if src_pl["id"] == dest_pl["id"]:
    st.warning("Pick two different playlists.")
    st.stop()

if st.button(f"Scan '{src_pl['name']}' → '{dest_pl['name']}'", type="primary", width="stretch"):
    with loading_task(
        f"Comparing '{src_pl['name']}' and '{dest_pl['name']}'...",
        done_label="Comparison complete",
        expanded=True,
    ) as task:
        task.write(f"Fetching tracks from '{src_pl['name']}'...")
        if src_pl.get("is_liked"):
            src_tracks, src_local = fetch_liked_tracks(sp), 0
        else:
            src_tracks, src_local = fetch_playlist_tracks(sp, src_pl["id"])

        task.write(f"Fetching tracks from '{dest_pl['name']}'...")
        dest_tracks, _ = fetch_playlist_tracks(sp, dest_pl["id"])

        task.write(f"Comparing {len(src_tracks):,} tracks against {len(dest_tracks):,} tracks...")
        dest_uris = {t["uri"] for t in dest_tracks}
        dest_isrcs = {t["isrc"] for t in dest_tracks if t["isrc"]}
        dest_norms = {t["norm_key"]: t["name"] for t in dest_tracks}

        seen_src_uris = set()
        seen_src_isrcs = set()

        new_tracks = []
        similar_tracks = []
        exact_skipped = 0

        for t in src_tracks:
            if (
                t["uri"] in dest_uris
                or (t["isrc"] and t["isrc"] in dest_isrcs)
                or t["uri"] in seen_src_uris
                or (t["isrc"] and t["isrc"] in seen_src_isrcs)
            ):
                exact_skipped += 1
                continue

            seen_src_uris.add(t["uri"])
            if t["isrc"]:
                seen_src_isrcs.add(t["isrc"])

            if t["norm_key"] in dest_norms:
                similar_tracks.append({**t, "matched_name": dest_norms[t["norm_key"]]})
            else:
                new_tracks.append(t)

        st.session_state.copy_results = {
            "src_pl": src_pl,
            "dest_pl": dest_pl,
            "src_local": src_local,
            "new_tracks": new_tracks,
            "similar_tracks": similar_tracks,
            "exact_skipped": exact_skipped,
        }
        st.session_state.copy_confirming = False

res = st.session_state.copy_results
if not res:
    st.stop()

if res["src_local"]:
    st.caption(f"Skipped {res['src_local']} local file(s) in '{res['src_pl']['name']}'.")

m1, m2, m3 = st.columns(3)
m1.metric("New Tracks", len(res["new_tracks"]))
m2.metric("Similar Versions", len(res["similar_tracks"]))
m3.metric("Exact Duplicates Skipped", res["exact_skipped"])

if not res["new_tracks"] and not res["similar_tracks"]:
    st.success(f"Everything from **{res['src_pl']['name']}** is already in **{res['dest_pl']['name']}**!")
    st.stop()

st.divider()

selected_similar = []
if res["similar_tracks"]:
    with st.expander(f"Similar versions found ({len(res['similar_tracks'])}) — skipped by default", expanded=False):
        st.caption("Check any similar versions you still want to copy over:")
        for i, t in enumerate(res["similar_tracks"]):
            label = f"**{t['name']}** — {t['artist']}  `(matches: {t['matched_name']})`"
            if st.checkbox(label, value=False, key=f"copy_sim_{res['src_pl']['id']}_{i}"):
                selected_similar.append(t)

tracks_to_copy = res["new_tracks"] + selected_similar

if res["new_tracks"]:
    with st.expander(f"Preview {len(res['new_tracks'])} new track(s) to copy", expanded=False):
        for t in res["new_tracks"]:
            st.markdown(f"- **{t['name']}** — {t['artist']} *({t['album']})*")

st.divider()
if tracks_to_copy:
    if st.button(f"Copy {len(tracks_to_copy)} Track(s) into '{res['dest_pl']['name']}'", type="primary", width="stretch"):
        st.session_state.copy_confirming = True
else:
    st.button("No tracks selected to copy", disabled=True, width="stretch")

if st.session_state.copy_confirming and tracks_to_copy:
    with st.container(border=True):
        st.warning(
            f"Confirm adding **{len(tracks_to_copy)} track(s)** from **{res['src_pl']['name']}** "
            f"to **{res['dest_pl']['name']}**?"
        )
        c1, c2 = st.columns(2)
        if c1.button("✓ Yes, Copy Tracks", type="primary", width="stretch"):
            uris = [t["uri"] for t in tracks_to_copy]
            with loading_task(
                f"Copying {len(uris)} track(s) to '{res['dest_pl']['name']}'...",
                done_label="Tracks copied!",
                expanded=True,
            ):
                run_in_batches(
                    uris,
                    batch_size=100,
                    action=lambda chunk: sp.playlist_add_items(res["dest_pl"]["id"], chunk),
                    label=f"Adding tracks to '{res['dest_pl']['name']}'",
                )

            st.session_state.copy_results = None
            st.session_state.copy_confirming = False
            queue_toast(f"Added {len(uris)} track(s) to '{res['dest_pl']['name']}'", icon="✅")
            st.rerun()

        if c2.button("Cancel", width="stretch"):
            st.session_state.copy_confirming = False
            st.rerun()
