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

st.title("🔀 Remove Shared Songs")
st.caption(
    "Remove songs from one playlist if they already exist in another—"
    "leaving only the unique tracks behind."
)

if "playlists" not in st.session_state:
    with loading_task("Loading your playlists...", done_label="Playlists loaded") as task:
        task.write("Fetching editable playlists from Spotify...")
        st.session_state.playlists = fetch_editable_playlists(sp)


def fetch_tracks(pl):
    if pl.get("is_liked"):
        return fetch_liked_tracks(sp), 0
    return fetch_playlist_tracks(sp, pl["id"])


pl_options = {"❤️ Liked Songs": LIKED_SONGS_PL}
for pl in st.session_state.playlists:
    pl_options[f"{pl['name']} ({get_playlist_count(pl)} tracks)"] = pl

labels = list(pl_options.keys())

col1, col2 = st.columns(2)
with col1:
    dep_label = st.selectbox("Remove songs from", labels, index=min(1, len(labels) - 1))
with col2:
    keep_label = st.selectbox("If already in", labels, index=0)

dep_pl = pl_options[dep_label]
keep_pl = pl_options[keep_label]

if "cons_results" not in st.session_state:
    st.session_state.cons_results = None
if "cons_confirming" not in st.session_state:
    st.session_state.cons_confirming = False

if dep_pl["id"] == keep_pl["id"]:
    st.warning("Pick two different playlists to compare.")
    st.stop()

if st.button(f"Compare '{dep_pl['name']}' against '{keep_pl['name']}'", type="primary", width="stretch"):
    with loading_task(
        f"Comparing '{dep_pl['name']}' and '{keep_pl['name']}'...",
        done_label="Comparison complete",
        expanded=True,
    ) as task:
        task.write(f"Fetching tracks from '{dep_pl['name']}'...")
        dep_tracks, dep_local = fetch_tracks(dep_pl)
        task.write(f"Fetching tracks from '{keep_pl['name']}'...")
        keep_tracks, _ = fetch_tracks(keep_pl)
        task.write(f"Comparing {len(dep_tracks):,} tracks against {len(keep_tracks):,} tracks...")

        keep_uris = {t["uri"] for t in keep_tracks}
        keep_isrcs = {t["isrc"] for t in keep_tracks if t["isrc"]}
        keep_norms = {t["norm_key"]: t["name"] for t in keep_tracks}

        overlaps = []
        for t in dep_tracks:
            if t["uri"] in keep_uris or (t["isrc"] and t["isrc"] in keep_isrcs):
                overlaps.append({**t, "match_type": "exact", "matched_name": None})
            elif t["norm_key"] in keep_norms:
                overlaps.append({**t, "match_type": "similar", "matched_name": keep_norms[t["norm_key"]]})

        overlaps.sort(key=lambda t: t["name"].lower())
        st.session_state.cons_results = {
            "dep_pl": dep_pl,
            "keep_pl": keep_pl,
            "dep_total": len(dep_tracks),
            "dep_local": dep_local,
            "overlaps": overlaps,
        }
        st.session_state.cons_confirming = False

res = st.session_state.cons_results
if not res:
    st.stop()

overlaps = res["overlaps"]
if res["dep_local"]:
    st.caption(f"Skipped {res['dep_local']} local file(s) in '{res['dep_pl']['name']}'.")

if not overlaps:
    st.success(f"No shared songs found! All {res['dep_total']} track(s) in '{res['dep_pl']['name']}' are unique.")
    st.stop()

exact_count = sum(1 for o in overlaps if o["match_type"] == "exact")
similar_count = len(overlaps) - exact_count
unique_count = res["dep_total"] - len(overlaps)

m1, m2, m3 = st.columns(3)
m1.metric("Exact Matches", exact_count)
m2.metric("Similar Versions", similar_count)
m3.metric("Unique Remaining", unique_count)

st.divider()

select_mode = st.radio(
    "Quick select:",
    ["All shared songs", "Exact matches only", "None (pick manually)"],
    horizontal=True,
)

to_delete = []
for i, t in enumerate(overlaps):
    default_checked = (
        select_mode == "All shared songs"
        or (select_mode == "Exact matches only" and t["match_type"] == "exact")
    )
    badge = "🟢 exact" if t["match_type"] == "exact" else f"🟡 similar → {t['matched_name']}"
    label = f"**{t['name']}** — {t['artist']}  `{badge}`"
    if st.checkbox(label, value=default_checked, key=f"cons_{res['dep_pl']['id']}_{i}_{select_mode}"):
        to_delete.append(t)

st.divider()
if to_delete:
    if st.button(f"Review & Remove {len(to_delete)} Track(s) from '{res['dep_pl']['name']}'", type="primary", width="stretch"):
        st.session_state.cons_confirming = True
else:
    st.button("Select tracks above to remove", disabled=True, width="stretch")

if st.session_state.cons_confirming and to_delete:
    remaining_after = res["dep_total"] - len(to_delete)
    with st.container(border=True):
        st.warning(
            f"Confirm removing **{len(to_delete)} track(s)** from **{res['dep_pl']['name']}**? "
            f"({remaining_after} unique track(s) will remain.)"
        )
        c1, c2 = st.columns(2)
        with c1:
            if st.button("✓ Yes, Remove Shared Songs", type="primary", width="stretch"):
                with loading_task(
                    f"Removing {len(to_delete)} shared track(s)...",
                    done_label="Shared tracks removed!",
                    expanded=True,
                ):
                    if res["dep_pl"].get("is_liked"):
                        ids = list(dict.fromkeys(t["id"] for t in to_delete if t["id"]))
                        run_in_batches(
                            ids,
                            batch_size=50,
                            action=lambda chunk: sp.current_user_saved_tracks_delete(tracks=chunk),
                            label="Removing from Liked Songs",
                        )
                    else:
                        uris = list(dict.fromkeys(t["uri"] for t in to_delete))
                        run_in_batches(
                            uris,
                            batch_size=100,
                            action=lambda chunk: sp.playlist_remove_all_occurrences_of_items(res["dep_pl"]["id"], chunk),
                            label=f"Removing from '{res['dep_pl']['name']}'",
                        )

                st.session_state.cons_results = None
                st.session_state.cons_confirming = False
                queue_toast(
                    f"Removed {len(to_delete)} track(s) from '{res['dep_pl']['name']}' ({remaining_after} left)",
                    icon="✅",
                )
                st.rerun()
        with c2:
            if st.button("Cancel", width="stretch"):
                st.session_state.cons_confirming = False
                st.rerun()
