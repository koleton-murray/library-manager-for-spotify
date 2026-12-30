import csv
import io
import json
import re
import zipfile
from datetime import datetime
import streamlit as st
from core.auth import get_spotify_client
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

EXPORT_FIELDS = ["name", "artist", "album", "release_date", "duration", "added_at", "uri", "isrc"]

st.title("⬆️ Export Playlists")
st.caption("Back up any playlist to a downloadable CSV or JSON file (multiple playlists bundle into a ZIP).")

if "playlists" not in st.session_state:
    with st.spinner("Loading your playlists..."):
        st.session_state.playlists = fetch_editable_playlists(sp)

pl_options = {"❤️ Liked Songs": LIKED_SONGS_PL}
for pl in st.session_state.playlists:
    pl_options[f"{pl['name']} ({get_playlist_count(pl)} tracks)"] = pl

selected_labels = st.multiselect(
    "Select playlists to export",
    list(pl_options.keys()),
    default=["❤️ Liked Songs"],
)

fmt = st.radio("Export format", ["CSV (spreadsheets)", "JSON (structured backup)"], horizontal=True)
is_csv = fmt.startswith("CSV")

def safe_filename(name):
    cleaned = re.sub(r"[^a-zA-Z0-9_\- ]+", "", name).strip().replace(" ", "_")
    return cleaned or "playlist"

def serialize_tracks(tracks, as_csv):
    clean_rows = [{k: t.get(k, "") for k in EXPORT_FIELDS} for t in tracks]
    if as_csv:
        buf = io.StringIO()
        writer = csv.DictWriter(buf, fieldnames=EXPORT_FIELDS)
        writer.writeheader()
        writer.writerows(clean_rows)
        return buf.getvalue().encode("utf-8")
    return json.dumps(clean_rows, indent=2).encode("utf-8")

if "export_payload" not in st.session_state:
    st.session_state.export_payload = None

if st.button(
    f"Prepare Export ({len(selected_labels)} selected)",
    type="primary",
    disabled=not selected_labels,
    use_container_width=True,
):
    ext = "csv" if is_csv else "json"
    date_tag = datetime.now().strftime("%Y-%m-%d")
    progress = st.progress(0, text="Fetching tracks...")

    exported = {}
    for idx, label in enumerate(selected_labels):
        pl = pl_options[label]
        progress.progress((idx + 1) / len(selected_labels), text=f"Fetching {pl['name']}...")
        if pl.get("is_liked"):
            tracks = fetch_liked_tracks(sp)
        else:
            tracks, _ = fetch_playlist_tracks(sp, pl["id"])
        exported[pl["name"]] = tracks

    progress.empty()

    if len(exported) == 1:
        pl_name, tracks = next(iter(exported.items()))
        data = serialize_tracks(tracks, is_csv)
        filename = f"{safe_filename(pl_name)}_{date_tag}.{ext}"
        mime = "text/csv" if is_csv else "application/json"
    else:
        zip_buf = io.BytesIO()
        with zipfile.ZipFile(zip_buf, "w", zipfile.ZIP_DEFLATED) as zf:
            for pl_name, tracks in exported.items():
                zf.writestr(f"{safe_filename(pl_name)}.{ext}", serialize_tracks(tracks, is_csv))
        data = zip_buf.getvalue()
        filename = f"spotify_export_{date_tag}.zip"
        mime = "application/zip"

    total_tracks = sum(len(t) for t in exported.values())
    st.session_state.export_payload = {
        "data": data,
        "filename": filename,
        "mime": mime,
        "count": total_tracks,
        "playlists": len(exported),
    }

payload = st.session_state.export_payload
if payload:
    st.success(f"Ready! Exported **{payload['count']:,} tracks** across **{payload['playlists']}** playlist(s).")
    st.download_button(
        label=f"⬇️ Download {payload['filename']}",
        data=payload["data"],
        file_name=payload["filename"],
        mime=payload["mime"],
        type="primary",
        use_container_width=True,
    )
