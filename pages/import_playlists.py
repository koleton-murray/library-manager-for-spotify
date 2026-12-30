import csv
import io
import json
import streamlit as st
from core.auth import get_spotify_client, get_current_user
from core.loading import loading_task, queue_toast, run_in_batches
from core.tracks import fetch_editable_playlists, fetch_playlist_tracks, get_playlist_count

sp = get_spotify_client()
user = get_current_user(sp)

st.title("⬇️ Import Playlists")
st.caption("Restore a playlist from a CSV/JSON backup or paste a list of songs to match and import.")

if "playlists" not in st.session_state:
    with loading_task("Loading your playlists...", done_label="Playlists loaded") as task:
        task.write("Fetching editable playlists from Spotify...")
        st.session_state.playlists = fetch_editable_playlists(sp)
if "import_matched" not in st.session_state:
    st.session_state.import_matched = None
if "import_not_found" not in st.session_state:
    st.session_state.import_not_found = []
if "import_confirming" not in st.session_state:
    st.session_state.import_confirming = False

source_mode = st.radio(
    "Import source:",
    ["Upload CSV / JSON backup", "Paste song list"],
    horizontal=True,
)


def search_track(query):
    res = sp.search(q=query, type="track", limit=1)
    items = (res.get("tracks") or {}).get("items") or []
    if not items:
        return None
    t = items[0]
    artist = t["artists"][0]["name"] if t.get("artists") else "Unknown"
    return {
        "uri": t["uri"],
        "name": t["name"],
        "artist": artist,
        "album": t["album"]["name"] if t.get("album") else "Unknown",
    }


if source_mode == "Upload CSV / JSON backup":
    uploaded = st.file_uploader("Upload a .csv or .json file", type=["csv", "json"])
    if uploaded and st.button("Load Backup File", type="primary", use_container_width=True):
        with loading_task(
            f"Reading '{uploaded.name}'...",
            done_label="Backup file processed",
            expanded=True,
        ) as task:
            raw = uploaded.getvalue().decode("utf-8-sig")
            rows = json.loads(raw) if uploaded.name.endswith(".json") else list(csv.DictReader(io.StringIO(raw)))
            task.write(f"Found {len(rows):,} row(s). Matching tracks...")

            matched = []
            not_found = []

            def _process_row(chunk):
                row = chunk[0]
                uri = (row.get("uri") or "").strip()
                if uri.startswith("spotify:track:"):
                    matched.append({
                        "uri": uri,
                        "name": row.get("name") or uri,
                        "artist": row.get("artist") or "",
                        "album": row.get("album") or "",
                    })
                else:
                    q = f"{row.get('name', '')} {row.get('artist', '')}".strip()
                    hit = search_track(q) if q else None
                    if hit:
                        matched.append(hit)
                    elif q:
                        not_found.append(q)

            run_in_batches(rows, batch_size=1, action=_process_row, label="Processing tracks")

        st.session_state.import_matched = matched
        st.session_state.import_not_found = not_found
        st.session_state.import_confirming = False
else:
    pasted = st.text_area(
        "Paste songs (one per line, e.g. `Song Title - Artist`)",
        height=180,
        placeholder="Mr. Brightside - The Killers\nDreams - Fleetwood Mac",
    )
    if st.button("Match Songs on Spotify", type="primary", disabled=not pasted.strip(), use_container_width=True):
        lines = [ln.strip() for ln in pasted.splitlines() if ln.strip()]
        with loading_task(
            f"Searching Spotify for {len(lines)} song(s)...",
            done_label="Search complete",
            expanded=True,
        ):
            matched = []
            not_found = []

            def _match_line(chunk):
                line = chunk[0]
                hit = search_track(line)
                if hit:
                    matched.append(hit)
                else:
                    not_found.append(line)

            run_in_batches(lines, batch_size=1, action=_match_line, label="Matching songs")

        st.session_state.import_matched = matched
        st.session_state.import_not_found = not_found
        st.session_state.import_confirming = False

matched = st.session_state.import_matched
if matched is None:
    st.stop()

not_found = st.session_state.import_not_found

m1, m2 = st.columns(2)
m1.metric("Matched Tracks", len(matched))
m2.metric("Not Found", len(not_found))

if not_found:
    with st.expander(f"Could not match {len(not_found)} line(s)", expanded=False):
        for nf in not_found:
            st.markdown(f"- `{nf}`")

if not matched:
    st.warning("No tracks matched. Try adjusting the format or file.")
    st.stop()

with st.expander(f"Review {len(matched)} matched track(s)", expanded=len(matched) <= 25):
    selected = []
    for i, t in enumerate(matched):
        label = f"**{t['name']}** — {t['artist']}" if t["artist"] else f"**{t['name']}**"
        if st.checkbox(label, value=True, key=f"imp_trk_{i}_{t['uri']}"):
            selected.append(t)

st.divider()
dest_mode = st.radio(
    "Destination:",
    ["Create a new playlist", "Add to an existing playlist (deduped)"],
    horizontal=True,
)

target_pl = None
new_name = ""
make_public = False

if dest_mode == "Create a new playlist":
    new_name = st.text_input("New playlist name", value="Imported Playlist").strip()
    make_public = st.checkbox("Make playlist public", value=False)
else:
    pl_options = {f"{p['name']} ({get_playlist_count(p)} tracks)": p for p in st.session_state.playlists}
    dest_label = st.selectbox("Select destination playlist", list(pl_options.keys()))
    target_pl = pl_options[dest_label]

if selected and (target_pl or new_name):
    btn_text = (
        f"Create '{new_name}' with {len(selected)} Track(s)"
        if not target_pl
        else f"Add {len(selected)} Track(s) to '{target_pl['name']}'"
    )
    if st.button(btn_text, type="primary", use_container_width=True):
        st.session_state.import_confirming = True

if st.session_state.import_confirming and selected:
    with st.container(border=True):
        dest_desc = f"**{target_pl['name']}**" if target_pl else f"new playlist **{new_name}**"
        st.warning(f"Confirm importing **{len(selected)} track(s)** into {dest_desc}?")
        c1, c2 = st.columns(2)
        if c1.button("✓ Yes, Import Now", type="primary", use_container_width=True):
            dest_name = target_pl["name"] if target_pl else new_name
            uris = list(dict.fromkeys(t["uri"] for t in selected))

            with loading_task(
                f"Importing tracks into '{dest_name}'...",
                done_label="Import complete!",
                expanded=True,
            ) as task:
                if not target_pl:
                    task.write(f"Creating playlist '{new_name}'...")
                    target_pl = sp.user_playlist_create(user["id"], name=new_name, public=make_public)
                    st.session_state.playlists = fetch_editable_playlists(sp)
                    st.session_state.pop("library_overview", None)
                    uris_to_add = uris
                else:
                    task.write(f"Checking existing tracks in '{target_pl['name']}'...")
                    existing, _ = fetch_playlist_tracks(sp, target_pl["id"])
                    existing_uris = {t["uri"] for t in existing}
                    uris_to_add = [u for u in uris if u not in existing_uris]

                if uris_to_add:
                    run_in_batches(
                        uris_to_add,
                        batch_size=100,
                        action=lambda chunk: sp.playlist_add_items(target_pl["id"], chunk),
                        label=f"Adding tracks to '{target_pl['name']}'",
                    )

            skipped = len(uris) - len(uris_to_add)
            msg = f"Added {len(uris_to_add)} track(s) to '{target_pl['name']}'"
            if skipped:
                msg += f" ({skipped} duplicate(s) skipped)"
            st.session_state.import_matched = None
            st.session_state.import_confirming = False
            queue_toast(msg, icon="✅")
            st.rerun()

        if c2.button("Cancel", use_container_width=True):
            st.session_state.import_confirming = False
            st.rerun()
