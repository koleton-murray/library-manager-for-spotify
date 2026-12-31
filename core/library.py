import time
import streamlit as st
from core.loading import loading_task, run_in_batches
from core.scan_cache import (
    get_cached_overview,
    invalidate_cached_overview,
    invalidate_playlist_scans,
    save_cached_overview,
)
from core.tracks import (
    LIKED_SONGS_PL,
    fetch_editable_playlists,
    get_playlist_count,
    remove_playlist_tracks_safely,
)


def _set_playlist_total(pl: dict, new_total: int) -> None:
    safe_total = max(0, int(new_total))
    if isinstance(pl.get("tracks"), dict):
        pl["tracks"]["total"] = safe_total
    elif isinstance(pl.get("items"), dict):
        pl["items"]["total"] = safe_total
    else:
        pl["tracks"] = {"total": safe_total}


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
    """Re-fetch editable playlists and keep the overview cache in sync."""
    playlists = fetch_editable_playlists(sp)
    st.session_state.playlists = playlists

    existing_overview = st.session_state.get("library_overview") or get_cached_overview()
    if isinstance(existing_overview, dict) and isinstance(existing_overview.get("liked_total"), int):
        liked_total = existing_overview["liked_total"]
        save_cached_overview(playlists, liked_total)
        st.session_state.library_overview = {
            "playlists": playlists,
            "liked_total": liked_total,
            "scanned_at": time.time(),
        }
    else:
        st.session_state.pop("library_overview", None)
        invalidate_cached_overview()
    return playlists


def update_playlist_count(
    pl: dict,
    *,
    new_total: int | None = None,
    delta: int | None = None,
    invalidate_scans: bool = True,
) -> None:
    """Update a playlist's (or Liked Songs') cached track count in session state and disk cache."""
    pl_id = pl.get("id")
    if not pl_id:
        return

    is_liked = bool(pl.get("is_liked") or pl_id == LIKED_SONGS_PL["id"])
    overview = st.session_state.get("library_overview") or get_cached_overview()
    playlists = st.session_state.get("playlists")

    if is_liked:
        if isinstance(overview, dict) and isinstance(overview.get("liked_total"), int):
            current = overview["liked_total"]
            updated = new_total if new_total is not None else (current + delta if delta is not None else current)
            overview["liked_total"] = max(0, int(updated))
            if "library_overview" in st.session_state:
                st.session_state.library_overview = overview
            if isinstance(overview.get("playlists"), list):
                save_cached_overview(overview["playlists"], overview["liked_total"])
    else:
        seen: set[int] = set()

        def _apply(target: dict) -> None:
            obj_id = id(target)
            if obj_id in seen:
                return
            seen.add(obj_id)
            current = get_playlist_count(target)
            if new_total is not None:
                _set_playlist_total(target, new_total)
            elif delta is not None and isinstance(current, int):
                _set_playlist_total(target, current + delta)

        _apply(pl)

        if isinstance(playlists, list):
            for item in playlists:
                if item.get("id") == pl_id:
                    _apply(item)

        if isinstance(overview, dict) and isinstance(overview.get("playlists"), list):
            for item in overview["playlists"]:
                if item.get("id") == pl_id:
                    _apply(item)
            if "library_overview" in st.session_state:
                st.session_state.library_overview = overview
            if isinstance(overview.get("liked_total"), int):
                save_cached_overview(overview["playlists"], overview["liked_total"])

    if invalidate_scans:
        invalidate_playlist_scans(pl_id)


def update_playlist_details(
    playlist_id: str,
    *,
    name: str | None = None,
    description: str | None = None,
) -> None:
    """Update a playlist's name/description in session state and disk cache immediately.

    Avoids stale reads from Spotify's eventually consistent GET /me/playlists
    right after playlist_change_details().
    """
    if not playlist_id:
        return

    def _apply(target: dict) -> None:
        if name is not None:
            target["name"] = name
        if description is not None:
            target["description"] = description

    playlists = st.session_state.get("playlists")
    if isinstance(playlists, list):
        for item in playlists:
            if item.get("id") == playlist_id:
                _apply(item)
        if name is not None:
            playlists.sort(key=lambda p: p["name"].lower())

    overview = st.session_state.get("library_overview") or get_cached_overview()
    if isinstance(overview, dict) and isinstance(overview.get("playlists"), list):
        for item in overview["playlists"]:
            if item.get("id") == playlist_id:
                _apply(item)
        if name is not None:
            overview["playlists"].sort(key=lambda p: p["name"].lower())
        if "library_overview" in st.session_state:
            st.session_state.library_overview = overview
        if isinstance(overview.get("liked_total"), int):
            save_cached_overview(overview["playlists"], overview["liked_total"])


def remove_playlists_from_cache(playlist_ids: set[str]) -> None:
    """Drop deleted playlists from session state and disk cache immediately."""
    if not playlist_ids:
        return

    playlists = st.session_state.get("playlists")
    if isinstance(playlists, list):
        st.session_state.playlists = [p for p in playlists if p.get("id") not in playlist_ids]

    overview = st.session_state.get("library_overview") or get_cached_overview()
    if isinstance(overview, dict) and isinstance(overview.get("playlists"), list):
        overview["playlists"] = [p for p in overview["playlists"] if p.get("id") not in playlist_ids]
        if "library_overview" in st.session_state:
            st.session_state.library_overview = overview
        if isinstance(overview.get("liked_total"), int):
            save_cached_overview(overview["playlists"], overview["liked_total"])

    for pl_id in playlist_ids:
        invalidate_playlist_scans(pl_id)


def build_playlist_options(playlists: list[dict], *, include_liked: bool = False) -> dict[str, dict]:
    """Build a {display_label: playlist_dict} mapping for selectbox / multiselect."""
    options: dict[str, dict] = {}
    if include_liked:
        options[LIKED_SONGS_PL["name"]] = LIKED_SONGS_PL
    for pl in playlists:
        base = f"{pl['name']} ({get_playlist_count(pl)} tracks)"
        label = base
        idx = 2
        while label in options:
            label = f"{base} #{idx}"
            idx += 1
        options[label] = pl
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
            batch_size=40,
            action=lambda chunk: sp.current_user_saved_tracks_delete(tracks=chunk),
            label="Removing from Liked Songs",
        )
        removed_count = len(ids)
    elif all_tracks is not None:
        remove_playlist_tracks_safely(sp, pl["id"], all_tracks, to_delete)
        removed_count = len(to_delete)
    else:
        uris = list(dict.fromkeys(t["uri"] for t in to_delete if t.get("uri")))
        run_in_batches(
            uris,
            batch_size=100,
            action=lambda chunk: sp.playlist_remove_all_occurrences_of_items(pl["id"], chunk),
            label=f"Removing from '{pl['name']}'",
        )
        removed_count = len(to_delete)

    if removed_count:
        update_playlist_count(pl, delta=-removed_count)


def add_playlist_to_cache(pl: dict) -> None:
    """Insert a newly created playlist into session state and disk cache immediately."""
    pl_id = pl.get("id")
    if not pl_id:
        return

    playlists = st.session_state.get("playlists")
    if isinstance(playlists, list) and not any(p.get("id") == pl_id for p in playlists):
        playlists.append(pl)
        playlists.sort(key=lambda p: p["name"].lower())

    overview = st.session_state.get("library_overview") or get_cached_overview()
    if isinstance(overview, dict) and isinstance(overview.get("playlists"), list):
        if not any(p.get("id") == pl_id for p in overview["playlists"]):
            overview["playlists"].append(pl)
            overview["playlists"].sort(key=lambda p: p["name"].lower())
        if "library_overview" in st.session_state:
            st.session_state.library_overview = overview
        if isinstance(overview.get("liked_total"), int):
            save_cached_overview(overview["playlists"], overview["liked_total"])


def create_playlist(sp, name: str, *, description: str = "") -> dict:
    """Create a playlist for the current user via POST /me/playlists and update cache in place."""
    created = sp.current_user_playlist_create(name=name, description=description)
    add_playlist_to_cache(created)
    return created


def add_tracks(
    sp,
    pl: dict,
    uris: list[str],
    *,
    label: str | None = None,
    update_cache: bool = True,
) -> int:
    """Add track URIs to a playlist in batches of 100 and update cached track counts."""
    if not uris:
        return 0
    run_in_batches(
        uris,
        batch_size=100,
        action=lambda chunk: sp.playlist_add_items(pl["id"], chunk),
        label=label or f"Adding tracks to '{pl['name']}'",
    )
    if update_cache:
        update_playlist_count(pl, delta=len(uris))
    return len(uris)


def remove_playlists(sp, playlists: list[dict]) -> None:
    """Unfollow/remove playlists via Spotify's DELETE /me/library endpoint.

    Spotipy 2.26.1's current_user_unfollow_playlist still calls the removed
    DELETE /playlists/{id}/followers endpoint, which returns 403 on Personal apps.
    """
    if hasattr(sp, "_delete"):
        uris = list(
            dict.fromkeys(
                p.get("uri") or f"spotify:playlist:{p['id']}"
                for p in playlists
                if p.get("uri") or p.get("id")
            )
        )
        run_in_batches(
            uris,
            batch_size=40,
            action=lambda chunk: sp._delete("me/library", uris=",".join(chunk)),
            label="Removing playlists",
        )
    else:
        run_in_batches(
            playlists,
            batch_size=1,
            action=lambda chunk: sp.current_user_unfollow_playlist(chunk[0]["id"]),
            label="Removing playlists",
        )
