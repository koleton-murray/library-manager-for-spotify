import streamlit as st
from core.auth import get_spotify_client
from core.library import add_tracks, build_playlist_options, ensure_playlists
from core.loading import loading_task, queue_toast
from core.tracks import compare_tracks, fetch_any_tracks
from core.ui import pluralize, render_confirmation_card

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
        diff = compare_tracks(src_tracks, dest_tracks, dedupe_source=True)

        st.session_state.copy_results = {
            "src_pl": src_pl,
            "dest_pl": dest_pl,
            "src_local": src_local,
            "new_tracks": diff["unique"],
            "similar_tracks": diff["similar"],
            "exact_skipped": len(diff["exact"]),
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
        f"Copy {pluralize(len(tracks_to_copy), 'track')} to '{res['dest_pl']['name']}'",
        type="primary",
        width="stretch",
        key="copy_start_btn",
    ):
        st.session_state.copy_confirming = True
        st.rerun()
else:
    if render_confirmation_card(
        state_key="copy_confirming",
        warning_text=(
            f"Add **{pluralize(len(tracks_to_copy), 'track')}** from **{res['src_pl']['name']}** "
            f"to **{res['dest_pl']['name']}**?"
        ),
        confirm_label="Copy Tracks",
        key_prefix="copy",
    ):
        uris = [t["uri"] for t in tracks_to_copy]
        with loading_task(
            f"Copying {pluralize(len(uris), 'track')} to '{res['dest_pl']['name']}'...",
            done_label="Tracks copied!",
            expanded=True,
        ):
            add_tracks(sp, res["dest_pl"], uris)

        st.session_state.copy_results = None
        st.session_state.copy_confirming = False
        queue_toast(f"Added {pluralize(len(uris), 'track')} to '{res['dest_pl']['name']}'", icon="✅")
        st.rerun()
