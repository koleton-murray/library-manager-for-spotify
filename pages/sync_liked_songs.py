from datetime import datetime
import streamlit as st
from core.auth import get_spotify_client, get_current_user
from core.loading import loading_task, queue_toast, run_in_batches
from core.tracks import fetch_editable_playlists, fetch_liked_tracks, get_playlist_count

sp = get_spotify_client()

user = get_current_user(sp)
display_name = (user.get("display_name") or user["id"]).strip()
first_name = display_name.split()[0]
suggested_name = f"{first_name}'s Liked Songs"
DEFAULT_DESCRIPTION = "A taste of the music I like. (A duplicate of my liked songs playlist.)"

st.title("🔄 Sync Liked Songs")
st.caption("Mirror your Liked Songs to a shareable playlist so friends can listen and follow along.")

if "playlists" not in st.session_state:
    with loading_task("Loading your playlists...", done_label="Playlists loaded") as task:
        task.write("Fetching editable playlists from Spotify...")
        st.session_state.playlists = fetch_editable_playlists(sp)
if "sync_confirming" not in st.session_state:
    st.session_state.sync_confirming = False

mode = st.radio(
    "Destination:",
    ["Sync to an existing playlist", "Create a new public playlist"],
    horizontal=True,
    on_change=lambda: st.session_state.update(sync_confirming=False),
)

playlists = st.session_state.playlists
pl_names = [pl["name"] for pl in playlists]

target_pl = None
new_pl_name = ""
make_public = True

if mode == "Sync to an existing playlist":
    if not playlists:
        st.info("You don't have any editable playlists yet. Switch to **Create a new public playlist** above.")
        st.stop()

    candidates = {
        f"{first_name}'s liked songs".lower(),
        f"{display_name}'s liked songs".lower(),
    }
    default_idx = next(
        (i for i, name in enumerate(pl_names) if name.lower() in candidates),
        next(
            (i for i, name in enumerate(pl_names) if "liked songs" in name.lower()),
            0,
        ),
    )

    target_name = st.selectbox("Target playlist", pl_names, index=default_idx)
    target_pl = playlists[pl_names.index(target_name)]
else:
    name_options = [f"Display name ({display_name}'s Liked Songs)"]
    if first_name != display_name:
        name_options.insert(0, f"First name ({first_name}'s Liked Songs)")
    name_options.append("Custom")

    name_choice = st.radio(
        "Playlist name:",
        name_options,
        horizontal=True,
        on_change=lambda: st.session_state.update(sync_confirming=False),
    )

    if name_choice.startswith("First name"):
        new_pl_name = f"{first_name}'s Liked Songs"
    elif name_choice.startswith("Display name"):
        new_pl_name = f"{display_name}'s Liked Songs"
    else:
        new_pl_name = st.text_input("Custom playlist name", value=suggested_name).strip()

    make_public = st.checkbox("Make playlist public (recommended for sharing with friends)", value=True)

desc_base = st.text_input("Description prefix", value=DEFAULT_DESCRIPTION)
today = datetime.now().strftime("%-m/%-d/%Y")
new_description = f"{desc_base.strip()} ~ Last updated {today}"

with st.container(border=True):
    if target_pl:
        st.markdown(f"**Target:** {target_pl['name']} ({get_playlist_count(target_pl)} tracks currently)")
    else:
        visibility = "Public" if make_public else "Private"
        st.markdown(f"**New playlist:** {new_pl_name or '(enter a name above)'} ({visibility})")
    st.markdown(f"**Description:** `{new_description}`")

if mode == "Create a new public playlist" and not new_pl_name:
    st.warning("Enter a name for the new playlist to continue.")
    st.stop()

btn_label = (
    f"Sync Liked Songs to '{target_pl['name']}'"
    if target_pl
    else f"Create '{new_pl_name}' & Sync Liked Songs"
)

if st.button(btn_label, type="primary", width="stretch"):
    st.session_state.sync_confirming = True

if st.session_state.sync_confirming:
    with st.container(border=True):
        if target_pl:
            st.warning(
                f"This will replace all tracks in **{target_pl['name']}** with your current Liked Songs "
                "(your playlist link and cover photo will stay intact)."
            )
        else:
            st.warning(
                f"This will create a new {'public' if make_public else 'private'} playlist named "
                f"**{new_pl_name}** and fill it with all of your Liked Songs."
            )

        c1, c2 = st.columns(2)
        if c1.button("✓ Yes, Sync Now", type="primary", width="stretch"):
            dest_name = target_pl["name"] if target_pl else new_pl_name
            with loading_task(
                f"Syncing Liked Songs to '{dest_name}'...",
                done_label=f"Synced to '{dest_name}'!",
                expanded=True,
            ) as task:
                task.write("Fetching your Liked Songs...")
                liked = fetch_liked_tracks(sp)
                uris = [t["uri"] for t in liked]

                if not target_pl:
                    task.write(f"Creating playlist '{new_pl_name}'...")
                    target_pl = sp.user_playlist_create(
                        user["id"],
                        name=new_pl_name,
                        public=make_public,
                        description=new_description,
                    )
                    st.session_state.playlists = fetch_editable_playlists(sp)
                    task.write(f"Uploading {len(uris):,} tracks...")
                    run_in_batches(
                        uris,
                        batch_size=100,
                        action=lambda chunk: sp.playlist_add_items(target_pl["id"], chunk),
                        label="Uploading tracks",
                    )
                else:
                    task.write(f"Replacing tracks in '{target_pl['name']}'...")
                    sp.playlist_replace_items(target_pl["id"], uris[:100])
                    if len(uris) > 100:
                        run_in_batches(
                            uris[100:],
                            batch_size=100,
                            action=lambda chunk: sp.playlist_add_items(target_pl["id"], chunk),
                            label="Uploading remaining tracks",
                        )
                    task.write("Updating playlist description...")
                    sp.playlist_change_details(target_pl["id"], description=new_description)

            st.session_state.sync_confirming = False
            queue_toast(f"Synced {len(uris):,} Liked Songs to '{target_pl['name']}'", icon="✅")
            st.rerun()

        if c2.button("Cancel", width="stretch"):
            st.session_state.sync_confirming = False
            st.rerun()
