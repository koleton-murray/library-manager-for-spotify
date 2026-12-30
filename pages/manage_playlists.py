import streamlit as st
from core.auth import get_spotify_client, get_current_user
from core.loading import loading_task, queue_toast, run_in_batches
from core.tracks import fetch_editable_playlists, get_playlist_count

sp = get_spotify_client()
user = get_current_user(sp)

st.title("✏️ Manage Playlists")
st.caption("Edit playlist names and descriptions, bulk-toggle visibility, or clean up empty and unwanted playlists.")

if "playlists" not in st.session_state:
    with loading_task("Loading your playlists...", done_label="Playlists loaded") as task:
        task.write("Fetching editable playlists from Spotify...")
        st.session_state.playlists = fetch_editable_playlists(sp)

# Only playlists you own can have their metadata/visibility modified
owned_playlists = [p for p in st.session_state.playlists if p["owner"]["id"] == user["id"]]

if not owned_playlists:
    st.info("No owned playlists found.")
    st.stop()

tab_edit, tab_bulk, tab_cleanup = st.tabs(["Edit Metadata", "Bulk Visibility", "Cleanup & Delete"])

# --- Tab 1: Edit Single Playlist Metadata ---
with tab_edit:
    pl_options = {f"{p['name']} ({get_playlist_count(p)} tracks)": p for p in owned_playlists}
    selected_label = st.selectbox("Select a playlist to edit", list(pl_options.keys()))
    pl = pl_options[selected_label]

    pl_images = pl.get("images") or []
    thumb_url = pl_images[0]["url"] if pl_images else None

    c1, c2 = st.columns([1, 4], vertical_alignment="center")
    with c1:
        if thumb_url:
            st.markdown(
                f'<img src="{thumb_url}" style="width:80px; height:80px; object-fit:cover; border-radius:6px;" />',
                unsafe_allow_html=True,
            )
        else:
            st.markdown("## 🎵")
    with c2:
        st.markdown(f"**{pl['name']}**")
        vis_text = "🤝 Collaborative" if pl.get("collaborative") else ("🌐 Public" if pl.get("public") else "🔒 Private")
        st.caption(f"{vis_text}  •  {get_playlist_count(pl)} tracks")

    with st.form(key=f"edit_form_{pl['id']}"):
        new_name = st.text_input("Playlist name", value=pl["name"])
        new_desc = st.text_area("Description", value=pl.get("description") or "")
        is_public = st.checkbox(
            "Public playlist",
            value=bool(pl.get("public")),
            disabled=bool(pl.get("collaborative")),
            help="Collaborative playlists cannot be made public on Spotify.",
        )
        submitted = st.form_submit_button("Save Changes", type="primary", use_container_width=True)

        if submitted:
            if not new_name.strip():
                st.error("Playlist name cannot be empty.")
            else:
                clean_name = new_name.strip()
                with loading_task(
                    f"Saving changes to '{clean_name}'...",
                    done_label="Changes saved!",
                    expanded=True,
                ) as task:
                    task.write("Updating playlist details on Spotify...")
                    kwargs = {"name": clean_name, "description": new_desc.strip()}
                    if not pl.get("collaborative"):
                        kwargs["public"] = is_public
                    sp.playlist_change_details(pl["id"], **kwargs)
                    task.write("Refreshing your playlist library...")
                    st.session_state.playlists = fetch_editable_playlists(sp)
                    st.session_state.pop("library_overview", None)

                queue_toast(f"Updated '{clean_name}'!", icon="✅")
                st.rerun()

# --- Tab 2: Bulk Visibility Toggle ---
with tab_bulk:
    st.caption("Toggle Public/Private visibility across multiple playlists at once.")
    non_collab = [p for p in owned_playlists if not p.get("collaborative")]

    changes = []
    for p in non_collab:
        current = bool(p.get("public"))
        c1, c2 = st.columns([4, 1], vertical_alignment="center")
        with c1:
            st.markdown(f"**{p['name']}** ({get_playlist_count(p)} tracks)")
        with c2:
            toggled = st.toggle("Public", value=current, key=f"vis_{p['id']}")
        if toggled != current:
            changes.append((p, toggled))

    st.divider()
    if changes:
        if st.button(f"Apply {len(changes)} Visibility Change(s)", type="primary", use_container_width=True):
            with loading_task(
                f"Updating visibility on {len(changes)} playlist(s)...",
                done_label="Visibility updated!",
                expanded=True,
            ) as task:
                run_in_batches(
                    changes,
                    batch_size=1,
                    action=lambda chunk: sp.playlist_change_details(chunk[0][0]["id"], public=chunk[0][1]),
                    label="Updating visibility",
                )
                task.write("Refreshing your playlist library...")
                st.session_state.playlists = fetch_editable_playlists(sp)
                st.session_state.pop("library_overview", None)

            queue_toast(f"Updated visibility on {len(changes)} playlist(s)!", icon="✅")
            st.rerun()
    else:
        st.button("Toggle switches above to make changes", disabled=True, use_container_width=True)

# --- Tab 3: Cleanup & Delete ---
with tab_cleanup:
    if "cleanup_confirming" not in st.session_state:
        st.session_state.cleanup_confirming = False

    only_empty = st.checkbox("Show only empty playlists (0 tracks)", value=False)
    candidates = [p for p in owned_playlists if not only_empty or get_playlist_count(p) == 0]

    if not candidates:
        st.success("No empty playlists found!")
    else:
        st.caption("Select playlists to remove from your Spotify library.")
        to_delete = []
        for p in candidates:
            count = get_playlist_count(p)
            badge = "🟡 empty" if count == 0 else f"{count} tracks"
            if st.checkbox(f"**{p['name']}** (`{badge}`)", key=f"del_pl_{p['id']}"):
                to_delete.append(p)

        st.divider()
        if to_delete:
            if st.button(f"Review & Delete {len(to_delete)} Playlist(s)", type="primary", use_container_width=True):
                st.session_state.cleanup_confirming = True
        else:
            st.button("Select playlists above to delete", disabled=True, use_container_width=True)

        if st.session_state.cleanup_confirming and to_delete:
            with st.container(border=True):
                st.warning(f"Confirm deleting **{len(to_delete)} playlist(s)** from your library?")
                for p in to_delete:
                    st.markdown(f"- **{p['name']}** ({get_playlist_count(p)} tracks)")
                c1, c2 = st.columns(2)
                if c1.button("✓ Yes, Delete Them", type="primary", use_container_width=True):
                    with loading_task(
                        f"Deleting {len(to_delete)} playlist(s)...",
                        done_label="Playlists deleted!",
                        expanded=True,
                    ) as task:
                        run_in_batches(
                            to_delete,
                            batch_size=1,
                            action=lambda chunk: sp.current_user_unfollow_playlist(chunk[0]["id"]),
                            label="Removing playlists",
                        )
                        task.write("Refreshing your playlist library...")
                        st.session_state.playlists = fetch_editable_playlists(sp)
                        st.session_state.pop("library_overview", None)
                        st.session_state.cleanup_confirming = False

                    queue_toast(f"Deleted {len(to_delete)} playlist(s).", icon="✅")
                    st.rerun()
                if c2.button("Cancel", use_container_width=True):
                    st.session_state.cleanup_confirming = False
                    st.rerun()
