import csv
import io
import json
import re
import streamlit as st
from core.auth import get_spotify_client
from core.library import build_playlist_options, ensure_playlists, refresh_playlists, update_playlist_count
from core.loading import loading_task, queue_toast, run_in_batches
from core.tracks import fetch_playlist_tracks

_TRACK_URI_RE = re.compile(r"^spotify:track:([0-9A-Za-z]+)$")
_TRACK_URL_RE = re.compile(
    r"^(?:https?://)?open\.spotify\.com/(?:intl-\w\w/)?track/([0-9A-Za-z]+)(?:\?.*)?$"
)


def _normalize_track_uri(raw: str | None) -> str | None:
    val = (raw or "").strip()
    if not val:
        return None
    m = _TRACK_URI_RE.match(val) or _TRACK_URL_RE.match(val)
    return f"spotify:track:{m.group(1)}" if m else None


sp = get_spotify_client()

st.title(":material/upload: Import Playlists")
st.caption("Restore a playlist from a CSV/JSON backup or paste a list of songs to match and import.")

playlists = ensure_playlists(sp)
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
    if uploaded and st.button("Load Backup File", type="primary", width="stretch"):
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
                uri = _normalize_track_uri(row.get("uri"))
                if uri:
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
    if st.button("Match Songs on Spotify", type="primary", disabled=not pasted.strip(), width="stretch"):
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

def _run_import(*, selected_tracks: list[dict], target_pl: dict | None, new_name: str) -> None:
    dest_name = target_pl["name"] if target_pl else new_name
    raw_uris = list(dict.fromkeys(t["uri"] for t in selected_tracks))
    uris = []
    invalid_uris = []
    for u in raw_uris:
        norm = _normalize_track_uri(u)
        if norm:
            uris.append(norm)
        else:
            invalid_uris.append(u)

    if not uris:
        sample = f" (e.g. `{invalid_uris[0]}`)" if invalid_uris else ""
        st.error(
            f"None of the selected tracks have a valid Spotify track URI{sample}. "
            "Try re-loading the file so invalid URIs can be matched by title and artist."
        )
        st.stop()

    with loading_task(
        f"Importing tracks into '{dest_name}'...",
        done_label="Import complete!",
        expanded=True,
    ) as task:
        if not target_pl:
            task.write(f"Creating playlist '{new_name}'...")
            target_pl = sp.current_user_playlist_create(name=new_name)
            refresh_playlists(sp)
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
            update_playlist_count(target_pl, delta=len(uris_to_add))

    skipped = len(uris) - len(uris_to_add)
    notes = []
    if skipped:
        notes.append(f"{skipped} duplicate(s) skipped")
    if invalid_uris:
        notes.append(f"{len(invalid_uris)} invalid URI(s) skipped")
    msg = f"Added {len(uris_to_add)} track(s) to '{target_pl['name']}'"
    if notes:
        msg += f" ({', '.join(notes)})"
    st.session_state.import_matched = None
    st.session_state.import_confirming = False
    queue_toast(msg, icon="✅")
    st.rerun()


st.divider()
dest_mode = st.radio(
    "Destination:",
    ["Create a new playlist", "Add to an existing playlist (deduped)"],
    horizontal=True,
    on_change=lambda: st.session_state.update(import_confirming=False),
)

if dest_mode == "Create a new playlist":
    with st.form("import_create_form"):
        new_name = st.text_input("New playlist name", value="Imported Playlist")
        track_word = "track" if len(selected) == 1 else "tracks"
        submitted = st.form_submit_button(
            f"Create & Import ({len(selected)} {track_word})",
            type="primary",
            width="stretch",
            disabled=not selected,
        )
    if submitted:
        clean_name = new_name.strip()
        if not clean_name:
            st.error("Playlist name cannot be empty.")
        else:
            _run_import(selected_tracks=selected, target_pl=None, new_name=clean_name)
else:
    pl_options = build_playlist_options(playlists)
    dest_label = st.selectbox(
        "Select destination playlist",
        list(pl_options.keys()),
        index=None,
        placeholder="Select a playlist...",
    )
    target_pl = pl_options[dest_label] if dest_label else None

    if not selected or not target_pl:
        st.button(
            "Add Tracks",
            type="primary",
            disabled=True,
            width="stretch",
            key="import_add_disabled_btn",
        )
    elif not st.session_state.import_confirming:
        track_word = "track" if len(selected) == 1 else "tracks"
        if st.button(
            f"Add {len(selected)} {track_word} to '{target_pl['name']}'",
            type="primary",
            width="stretch",
            key="import_start_btn",
        ):
            st.session_state.import_confirming = True
            st.rerun()
    else:
        with st.container(border=True):
            st.warning(f"Import **{len(selected)} track(s)** into **{target_pl['name']}**?")
            c_cancel, c_confirm = st.columns(2)
            if c_cancel.button("Cancel", width="stretch", key="import_cancel_btn"):
                st.session_state.import_confirming = False
                st.rerun()
            if c_confirm.button("Add Tracks", type="primary", width="stretch", key="import_confirm_btn"):
                _run_import(selected_tracks=selected, target_pl=target_pl, new_name="")
