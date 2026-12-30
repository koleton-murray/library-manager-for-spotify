import streamlit as st
from core.auth import get_spotify_client
from core.library import build_playlist_options, ensure_playlists, update_playlist_count
from core.loading import loading_task, queue_toast, run_in_batches
from core.tracks import fetch_any_tracks

sp = get_spotify_client()

st.title(":material/content_copy: Copy Songs")
st.caption(
    "Copy all unique songs from one playlist into another. "
    "Exact duplicates are skipped automatically, and you can choose whether to include similar versions."
)

playlists = ensure_playlists(sp)
if not playlists:
    st.info("No editable playlists found.")
    st.stop()

source_options = build_playlist_options(playlists, include_liked=True)
dest_options = build_playlist_options(playlists, include_liked=False)

col1, col2 = st.columns(2)
with col1:
    src_label = st.selectbox(
        "Copy songs from",
        list(source_options.keys()),
        index=None,
        placeholder="Select a playlist...",
    )
with col2:
    dest_label = st.selectbox(
        "Copy into",
        list(dest_options.keys()),
        index=None,
        placeholder="Select a playlist...",
    )

src_pl = source_options[src_label] if src_label else None
dest_pl = dest_options[dest_label] if dest_label else None

if "copy_results" not in st.session_state:
    st.session_state.copy_results = None
if "copy_confirming" not in st.session_state:
    st.session_state.copy_confirming = False

if not src_pl or not dest_pl:
    st.button("Scan playlists", type="primary", disabled=True, width="stretch")
elif src_pl["id"] == dest_pl["id"]:
    st.warning("Pick two different playlists.")
elif st.button(f"Scan '{src_pl['name']}' → '{dest_pl['name']}'", type="primary", width="stretch"):
    with loading_task(
        f"Comparing '{src_pl['name']}' and '{dest_pl['name']}'...",
        done_label="Comparison complete",
        expanded=True,
    ) as task:
        task.write(f"Fetching tracks from '{src_pl['name']}'...")
        src_tracks, src_local = fetch_any_tracks(sp, src_pl)

        task.write(f"Fetching tracks from '{dest_pl['name']}'...")
        dest_tracks, _ = fetch_any_tracks(sp, dest_pl)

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
if not tracks_to_copy:
    st.button("No tracks selected to copy", disabled=True, width="stretch", key="copy_disabled_btn")
elif not st.session_state.copy_confirming:
    if st.button(
        f"Copy {len(tracks_to_copy)} {'track' if len(tracks_to_copy) == 1 else 'tracks'} to '{res['dest_pl']['name']}'",
        type="primary",
        width="stretch",
        key="copy_start_btn",
    ):
        st.session_state.copy_confirming = True
        st.rerun()
else:
    with st.container(border=True):
        st.warning(
            f"Add **{len(tracks_to_copy)} track(s)** from **{res['src_pl']['name']}** "
            f"to **{res['dest_pl']['name']}**?"
        )
        c_cancel, c_confirm = st.columns(2)
        if c_cancel.button("Cancel", width="stretch", key="copy_cancel_btn"):
            st.session_state.copy_confirming = False
            st.rerun()

        if c_confirm.button("Copy Tracks", type="primary", width="stretch", key="copy_confirm_btn"):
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

            update_playlist_count(res["dest_pl"], delta=len(uris))
            st.session_state.copy_results = None
            st.session_state.copy_confirming = False
            queue_toast(f"Added {len(uris)} track(s) to '{res['dest_pl']['name']}'", icon="✅")
            st.rerun()
