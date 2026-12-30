import csv
import io
import json
import os
import re
import zipfile
from datetime import datetime
from pathlib import Path
import streamlit as st
from core.auth import get_spotify_client
from core.library import build_playlist_options, ensure_playlists
from core.loading import loading_task, queue_toast, run_in_batches
from core.tracks import fetch_any_tracks

sp = get_spotify_client()

EXPORT_FIELDS = ["name", "artist", "album", "release_date", "duration", "added_at", "uri", "isrc"]
IS_DESKTOP = os.getenv("SPOTIFY_DESKTOP") == "1"

st.title(":material/download: Export Playlists")
st.caption("Back up any playlist to a CSV or JSON file (multiple playlists bundle into a ZIP).")

playlists = ensure_playlists(sp)
pl_options = build_playlist_options(playlists, include_liked=True)


def clear_export_state() -> None:
    st.session_state.export_payload = None
    st.session_state.last_saved_export = None


if "export_payload" not in st.session_state:
    st.session_state.export_payload = None
if "last_saved_export" not in st.session_state:
    st.session_state.last_saved_export = None

selected_labels = st.multiselect(
    "Select playlists to export",
    list(pl_options.keys()),
    default=[],
    placeholder="Select playlists...",
    on_change=clear_export_state,
)

fmt = st.radio(
    "Export format",
    ["CSV", "JSON"],
    horizontal=True,
    on_change=clear_export_state,
)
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


def next_available_path(directory: Path, filename: str) -> Path:
    target = directory / filename
    if not target.exists():
        return target
    stem, suffix = target.stem, target.suffix
    idx = 1
    while (directory / f"{stem}_{idx}{suffix}").exists():
        idx += 1
    return directory / f"{stem}_{idx}{suffix}"

payload = st.session_state.export_payload

if not payload:
    if st.button(
        f"Prepare Export ({len(selected_labels)} {'playlist' if len(selected_labels) == 1 else 'playlists'} selected)",
        type="primary",
        disabled=not selected_labels,
        width="stretch",
        key="export_prepare_btn",
    ):
        ext = "csv" if is_csv else "json"
        date_tag = datetime.now().strftime("%Y-%m-%d")
        exported = {}

        with loading_task(
            f"Preparing export for {len(selected_labels)} playlist(s)...",
            done_label="Export ready!",
            expanded=True,
        ) as task:
            def _fetch_one(chunk):
                pl = pl_options[chunk[0]]
                tracks, _ = fetch_any_tracks(sp, pl)
                exported[pl["name"]] = tracks

            run_in_batches(
                selected_labels,
                batch_size=1,
                action=_fetch_one,
                label="Fetching playlists",
            )

            task.write("Packaging export file...")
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
        st.session_state.last_saved_export = None
        st.rerun()
else:
    if IS_DESKTOP:
        col_reset, col_save = st.columns([1, 3])
        with col_reset:
            if st.button("Reset", width="stretch", key="export_reset_desktop_btn"):
                clear_export_state()
                st.rerun()
        with col_save:
            if st.button(
                "Save to Downloads",
                type="primary",
                width="stretch",
                key="export_save_desktop_btn",
            ):
                downloads = Path.home() / "Downloads"
                downloads.mkdir(parents=True, exist_ok=True)
                target = next_available_path(downloads, payload["filename"])
                target.write_bytes(payload["data"])
                st.session_state.last_saved_export = str(target)
                queue_toast(f"Saved {target.name} to Downloads", icon="✅")
                st.rerun()

        if st.session_state.last_saved_export:
            st.caption(f"Saved to `{st.session_state.last_saved_export}`")
    else:
        col_reset, col_dl = st.columns([1, 3])
        with col_reset:
            if st.button("Reset", width="stretch", key="export_reset_web_btn"):
                clear_export_state()
                st.rerun()
        with col_dl:
            st.download_button(
                label=f"Download {payload['filename']}",
                data=payload["data"],
                file_name=payload["filename"],
                mime=payload["mime"],
                type="primary",
                width="stretch",
                on_click="ignore",
                key="export_download_web_btn",
            )