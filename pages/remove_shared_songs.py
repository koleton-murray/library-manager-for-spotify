import streamlit as st
from core.auth import get_spotify_client
from core.library import build_playlist_options, ensure_playlists, remove_tracks
from core.loading import loading_task, queue_toast
from core.tracks import fetch_any_tracks

sp = get_spotify_client()

st.title(":material/playlist_remove: Remove Shared Songs")
st.caption(
    "Remove songs from one playlist if they already exist in another—"
    "leaving only the unique tracks behind."
)

playlists = ensure_playlists(sp)
pl_options = build_playlist_options(playlists, include_liked=True)
labels = list(pl_options.keys())

col1, col2 = st.columns(2)
with col1:
    dep_label = st.selectbox(
        "Remove songs from",
        labels,
        index=None,
        placeholder="Select a playlist...",
    )
with col2:
    keep_label = st.selectbox(
        "If already in",
        labels,
        index=None,
        placeholder="Select a playlist...",
    )

dep_pl = pl_options[dep_label] if dep_label else None
keep_pl = pl_options[keep_label] if keep_label else None

if "cons_results" not in st.session_state:
    st.session_state.cons_results = None
if "cons_confirming" not in st.session_state:
    st.session_state.cons_confirming = False

if not dep_pl or not keep_pl:
    st.button("Compare playlists", type="primary", disabled=True, width="stretch")
elif dep_pl["id"] == keep_pl["id"]:
    st.warning("Pick two different playlists to compare.")
elif st.button(f"Compare '{dep_pl['name']}' against '{keep_pl['name']}'", type="primary", width="stretch"):
    with loading_task(
        f"Comparing '{dep_pl['name']}' and '{keep_pl['name']}'...",
        done_label="Comparison complete",
        expanded=True,
    ) as task:
        task.write(f"Fetching tracks from '{dep_pl['name']}'...")
        dep_tracks, dep_local = fetch_any_tracks(sp, dep_pl)
        task.write(f"Fetching tracks from '{keep_pl['name']}'...")
        keep_tracks, _ = fetch_any_tracks(sp, keep_pl)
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
if not to_delete:
    st.button("Select tracks above to remove", disabled=True, width="stretch", key="cons_disabled_btn")
elif not st.session_state.cons_confirming:
    if st.button(
        f"Remove {len(to_delete)} {'Track' if len(to_delete) == 1 else 'Tracks'} from '{res['dep_pl']['name']}'",
        type="primary",
        width="stretch",
        key="cons_start_btn",
    ):
        st.session_state.cons_confirming = True
        st.rerun()
else:
    remaining_after = res["dep_total"] - len(to_delete)
    with st.container(border=True):
        st.warning(
            f"Remove **{len(to_delete)} track(s)** from **{res['dep_pl']['name']}**? "
            f"({remaining_after} unique track(s) will remain.)"
        )
        c_cancel, c_confirm = st.columns(2)
        with c_cancel:
            if st.button("Cancel", width="stretch", key="cons_cancel_btn"):
                st.session_state.cons_confirming = False
                st.rerun()
        with c_confirm:
            confirm_label = "Remove Track" if len(to_delete) == 1 else "Remove Tracks"
            if st.button(confirm_label, type="primary", width="stretch", key="cons_confirm_btn"):
                with loading_task(
                    f"Removing {len(to_delete)} shared track(s)...",
                    done_label="Shared tracks removed!",
                    expanded=True,
                ):
                    remove_tracks(sp, res["dep_pl"], to_delete)

                st.session_state.cons_results = None
                st.session_state.cons_confirming = False
                queue_toast(
                    f"Removed {len(to_delete)} track(s) from '{res['dep_pl']['name']}' ({remaining_after} left)",
                    icon="✅",
                )
                st.rerun()
