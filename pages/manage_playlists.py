import html
import streamlit as st
from core.auth import get_current_user, get_spotify_client
from core.library import (
    build_playlist_options,
    ensure_playlists,
    refresh_playlists,
    remove_playlists,
    remove_playlists_from_cache,
    update_playlist_details,
)
from core.loading import loading_task, queue_toast
from core.tracks import get_playlist_count

sp = get_spotify_client()
user = get_current_user(sp)

header_cols = st.columns([4, 1], vertical_alignment="center")
with header_cols[0]:
    st.title(":material/tune: Manage Playlists")
with header_cols[1]:
    if st.button("↻ Refresh", width="stretch"):
        with loading_task("Refreshing your playlists...", done_label="Playlists refreshed") as task:
            task.write("Fetching latest playlists from Spotify...")
            refresh_playlists(sp)
        queue_toast("Playlists refreshed!", icon="✅")
        st.rerun()

st.caption("Edit playlist names and descriptions, or clean up empty and unwanted playlists.")

playlists = ensure_playlists(sp)

# Only playlists you own can have their details modified
owned_playlists = [p for p in playlists if p["owner"]["id"] == user["id"]]

if not owned_playlists:
    st.info("No owned playlists found.")
    st.stop()

tab_details, tab_cleanup = st.tabs(["Playlist Details", "Cleanup & Delete"])

# --- Tab 1: Playlist Details ---
with tab_details:
    pl_options = build_playlist_options(owned_playlists)
    selected_label = st.selectbox(
        "Select a playlist to edit",
        list(pl_options.keys()),
        index=None,
        placeholder="Select a playlist...",
    )

    if selected_label:
        pl = pl_options[selected_label]

        pl_images = pl.get("images") or []
        thumb_url = pl_images[0]["url"] if pl_images else None
        vis_text = "🤝 Collaborative" if pl.get("collaborative") else ("🌐 Public" if pl.get("public") else "🔒 Private")
        pl_name = html.escape(pl["name"])
        thumb_html = (
            f'<img src="{html.escape(thumb_url, quote=True)}" style="width:72px; height:72px; object-fit:cover; border-radius:6px; flex-shrink:0; display:block;" />'
            if thumb_url
            else '<div style="width:72px; height:72px; border-radius:6px; background:rgba(128,128,128,0.16); display:flex; align-items:center; justify-content:center; font-size:1.6rem; flex-shrink:0;">🎵</div>'
        )
        st.html(
            f"""
            <div style="display:flex; align-items:center; gap:16px; margin:8px 0 18px 0;">
                {thumb_html}
                <div style="min-width:0;">
                    <div style="font-size:1.05rem; font-weight:600; line-height:1.3;">{pl_name}</div>
                    <div style="font-size:0.85rem; opacity:0.68; margin-top:4px;">{vis_text} &middot; {get_playlist_count(pl)} tracks</div>
                </div>
            </div>
            """
        )

        with st.form(key=f"edit_form_{pl['id']}"):
            new_name = st.text_input("Playlist name", value=pl["name"])
            new_desc = st.text_area("Description", value=(pl.get("description") or "").strip())
            submitted = st.form_submit_button("Save Changes", type="primary", width="stretch")

            if submitted:
                if not new_name.strip():
                    st.error("Playlist name cannot be empty.")
                else:
                    clean_name = new_name.strip()
                    clean_desc = new_desc.strip()
                    with loading_task(
                        f"Saving changes to '{clean_name}'...",
                        done_label="Changes saved!",
                        expanded=True,
                    ) as task:
                        task.write("Updating playlist details on Spotify...")
                        # Spotify ignores empty string "" on PUT /playlists/{id};
                        # a single space clears the visible description.
                        sp.playlist_change_details(
                            pl["id"],
                            name=clean_name,
                            description=clean_desc or " ",
                        )
                        update_playlist_details(
                            pl["id"],
                            name=clean_name,
                            description=clean_desc,
                        )

                    queue_toast(f"Updated '{clean_name}'!", icon="✅")
                    st.rerun()

        st.caption("Note: Playlist visibility (Public/Private) can only be changed directly in Spotify.")

# --- Tab 2: Cleanup & Delete ---
with tab_cleanup:
    if "cleanup_confirming" not in st.session_state:
        st.session_state.cleanup_confirming = False

    only_empty = st.checkbox("Show only empty playlists", value=False)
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
        if not to_delete:
            st.button("Select playlists above to delete", disabled=True, width="stretch", key="cleanup_disabled_btn")
        elif not st.session_state.cleanup_confirming:
            if st.button(
                f"Delete {len(to_delete)} {'Playlist' if len(to_delete) == 1 else 'Playlists'}",
                type="primary",
                width="stretch",
                key="cleanup_start_btn",
            ):
                st.session_state.cleanup_confirming = True
                st.rerun()
        else:
            with st.container(border=True):
                st.warning(f"Delete **{len(to_delete)} playlist(s)** from your library?")
                for p in to_delete:
                    st.markdown(f"- **{p['name']}** ({get_playlist_count(p)} tracks)")
                c_cancel, c_confirm = st.columns(2)
                if c_cancel.button("Cancel", width="stretch", key="cleanup_cancel_btn"):
                    st.session_state.cleanup_confirming = False
                    st.rerun()
                confirm_label = "Delete Playlist" if len(to_delete) == 1 else "Delete Playlists"
                if c_confirm.button(confirm_label, type="primary", width="stretch", key="cleanup_confirm_btn"):
                    with loading_task(
                        f"Deleting {len(to_delete)} playlist(s)...",
                        done_label="Playlists deleted!",
                        expanded=True,
                    ):
                        remove_playlists(sp, to_delete)
                        remove_playlists_from_cache({p["id"] for p in to_delete})
                        st.session_state.cleanup_confirming = False

                    queue_toast(f"Deleted {len(to_delete)} playlist(s).", icon="✅")
                    st.rerun()
