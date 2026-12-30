import streamlit as st
from core.loading import loading_task, run_in_batches
from core.scan_cache import get_cached_overview, invalidate_cached_overview
from core.tracks import (
    LIKED_SONGS_PL,
    fetch_editable_playlists,
    get_playlist_count,
    remove_playlist_tracks_safely,
)

def ensure_playlists(sp) -> list[dict]:
    """Return cached editable playlists, checking local disk cache before Spotify."""
    if "playlists" not in st.session_state:
        cached = get_cached_overview()
        if cached:
            st.session_state.library_overview = cached
            st.session_state.playlists = cached["playlists"]
        else:
            with loading_task("Loading your playlists...", done_label="Playlists loaded") as task:
                task.write("Fetching editable playlists from Spotify...")
                st.session_state.playlists = fetch_editable_playlists(sp)
    return st.session_state.playlists


def refresh_playlists(sp) -> list[dict]:
    """Re-fetch editable playlists and invalidate the home page overview cache."""
    st.session_state.playlists = fetch_editable_playlists(sp)
    st.session_state.pop("library_overview", None)
    invalidate_cached_overview()
    return st.session_state.playlists


def build_playlist_options(playlists: list[dict], *, include_liked: bool = False) -> dict[str, dict]:
    """Build a {display_label: playlist_dict} mapping for selectbox / multiselect."""
    options: dict[str, dict] = {}
    if include_liked:
        options[LIKED_SONGS_PL["name"]] = LIKED_SONGS_PL
    for pl in playlists:
        options[f"{pl['name']} ({get_playlist_count(pl)} tracks)"] = pl
    return options


def remove_tracks(sp, pl: dict, to_delete: list[dict], *, all_tracks: list[dict] | None = None) -> None:
    """Remove tracks from Liked Songs or a playlist with batched progress feedback.

    Pass `all_tracks` when removing specific duplicate positions so exact-URI
    copies the user chose to keep are preserved.
    """
    if pl.get("is_liked"):
        ids = list(dict.fromkeys(t["id"] for t in to_delete if t.get("id")))
        run_in_batches(
            ids,
            batch_size=50,
            action=lambda chunk: sp.current_user_saved_tracks_delete(tracks=chunk),
            label="Removing from Liked Songs",
        )
    elif all_tracks is not None:
        remove_playlist_tracks_safely(sp, pl["id"], all_tracks, to_delete)
    else:
        uris = list(dict.fromkeys(t["uri"] for t in to_delete if t.get("uri")))
        run_in_batches(
            uris,
            batch_size=100,
            action=lambda chunk: sp.playlist_remove_all_occurrences_of_items(pl["id"], chunk),
            label=f"Removing from '{pl['name']}'",
        )
