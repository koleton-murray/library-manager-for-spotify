import re
from collections import defaultdict

LIKED_SONGS_PL = {
    "id": "__liked_songs__",
    "name": "Liked Songs",
    "is_liked": True,
}

def normalize_title(title):
    title = re.sub(r"\s*[\(\[].*?[\)\]]", "", title)
    title = re.sub(r"\s+-\s+.*", "", title)
    return re.sub(r"[^a-z0-9]", "", title.lower())

def format_duration(ms):
    seconds = ms // 1000
    return f"{seconds // 60}:{seconds % 60:02d}"

def get_playlist_count(pl):
    return (pl.get("tracks") or pl.get("items") or {}).get("total", "?")

def fetch_editable_playlists(sp):
    user_id = sp.current_user()["id"]
    playlists = []
    offset = 0
    while True:
        res = sp.current_user_playlists(limit=50, offset=offset)
        items = res.get("items", [])
        if not items:
            break
        for pl in items:
            if pl["owner"]["id"] == user_id or pl["collaborative"]:
                playlists.append(pl)
        offset += 50
    playlists.sort(key=lambda pl: pl["name"].lower())
    return playlists

_TRACK_FIELDS = (
    "id,uri,name,duration_ms,is_local,is_playable,restrictions,"
    "external_ids(isrc),artists(name),album(name,release_date)"
)
_PLAYLIST_ITEMS_FIELDS = f"items(added_at,track({_TRACK_FIELDS}),item({_TRACK_FIELDS}))"


def fetch_playlist_tracks(sp, playlist_id, market=None):
    tracks = []
    local_skipped = 0
    offset = 0
    while True:
        kwargs = {
            "limit": 100,
            "offset": offset,
            "additional_types": ("track",),
            "fields": _PLAYLIST_ITEMS_FIELDS,
        }
        if market:
            kwargs["market"] = market
        res = sp.playlist_items(playlist_id, **kwargs)
        items = res.get("items", [])
        if not items:
            break
        for i, item in enumerate(items):
            t = item.get("track") or item.get("item")
            if not t:
                continue
            if t.get("is_local") or not t.get("uri"):
                local_skipped += 1
                continue
            artist = t["artists"][0]["name"] if t.get("artists") else "Unknown"
            tracks.append({
                "pos": offset + i,
                "id": t.get("id"),
                "uri": t["uri"],
                "name": t["name"],
                "artist": artist,
                "album": t["album"]["name"] if t.get("album") else "Unknown",
                "release_date": t["album"]["release_date"] if t.get("album") else "",
                "duration": format_duration(t.get("duration_ms", 0)),
                "added_at": (item.get("added_at") or "")[:10],
                "isrc": t.get("external_ids", {}).get("isrc"),
                "is_playable": t.get("is_playable", True),
                "restrictions": t.get("restrictions"),
                "norm_key": (normalize_title(t["name"]), artist.lower()),
            })
        offset += 100
    return tracks, local_skipped

def fetch_liked_tracks(sp, market=None):
    tracks = []
    offset = 0
    while True:
        kwargs = {"limit": 50, "offset": offset}
        if market:
            kwargs["market"] = market
        res = sp.current_user_saved_tracks(**kwargs)
        items = res.get("items", [])
        if not items:
            break
        for i, item in enumerate(items):
            t = item.get("track") or item.get("item")
            if not t or t.get("is_local") or not t.get("uri"):
                continue
            artist = t["artists"][0]["name"] if t.get("artists") else "Unknown"
            tracks.append({
                "pos": offset + i,
                "id": t.get("id"),
                "uri": t["uri"],
                "name": t["name"],
                "artist": artist,
                "album": t["album"]["name"] if t.get("album") else "Unknown",
                "release_date": t["album"]["release_date"] if t.get("album") else "",
                "duration": format_duration(t.get("duration_ms", 0)),
                "added_at": (item.get("added_at") or "")[:10],
                "isrc": t.get("external_ids", {}).get("isrc"),
                "is_playable": t.get("is_playable", True),
                "restrictions": t.get("restrictions"),
                "norm_key": (normalize_title(t["name"]), artist.lower()),
            })
        offset += 50
    return tracks

def find_duplicate_groups(tracks):
    groups = defaultdict(list)
    for t in tracks:
        groups[tuple(t["norm_key"])].append(t)
    duplicates = [g for g in groups.values() if len(g) > 1]
    duplicates.sort(key=lambda g: g[0]["name"].lower())
    return duplicates

def remove_playlist_tracks_safely(sp, playlist_id, all_tracks, to_delete):
    deleted_positions = {t["pos"] for t in to_delete}
    removed_uris = {t["uri"] for t in to_delete}

    # Re-insert any exact-URI copies the user chose to keep
    to_readd = [
        t for t in all_tracks
        if t["uri"] in removed_uris and t["pos"] not in deleted_positions
    ]

    uri_list = list(removed_uris)
    for i in range(0, len(uri_list), 100):
        sp.playlist_remove_all_occurrences_of_items(playlist_id, uri_list[i:i + 100])

    for idx, t in enumerate(to_readd):
        removed_before = sum(
            1 for x in all_tracks if x["uri"] in removed_uris and x["pos"] < t["pos"]
        )
        target_pos = max(0, t["pos"] - removed_before + idx)
        sp.playlist_add_items(playlist_id, [t["uri"]], position=target_pos)

def compare_tracks(
    source_tracks: list[dict],
    target_tracks: list[dict],
    *,
    dedupe_source: bool = False,
) -> dict[str, list[dict]]:
    """Compare source_tracks against target_tracks using URI -> ISRC -> norm_key.

    Returns dict with keys: 'exact', 'similar', 'unique'.
    """
    target_uris = {t["uri"] for t in target_tracks}
    target_isrcs = {t["isrc"] for t in target_tracks if t.get("isrc")}
    target_norms = {tuple(t["norm_key"]): t["name"] for t in target_tracks}

    seen_uris: set[str] = set()
    seen_isrcs: set[str] = set()

    exact: list[dict] = []
    similar: list[dict] = []
    unique: list[dict] = []

    for t in source_tracks:
        isrc = t.get("isrc")
        is_exact = (
            t["uri"] in target_uris
            or (isrc and isrc in target_isrcs)
            or (dedupe_source and (t["uri"] in seen_uris or (isrc and isrc in seen_isrcs)))
        )
        if is_exact:
            exact.append(t)
            continue

        if dedupe_source:
            seen_uris.add(t["uri"])
            if isrc:
                seen_isrcs.add(isrc)

        nk = tuple(t["norm_key"])
        if nk in target_norms:
            similar.append({**t, "matched_name": target_norms[nk]})
        else:
            unique.append(t)

    return {"exact": exact, "similar": similar, "unique": unique}


def fetch_any_tracks(sp, pl, market=None):
    """Fetch tracks from either Liked Songs or a regular playlist.

    Returns (tracks, local_skipped).
    """
    if pl.get("is_liked"):
        return fetch_liked_tracks(sp, market=market), 0
    return fetch_playlist_tracks(sp, pl["id"], market=market)
