import json
import os
from pathlib import Path
import time
from typing import Any

import streamlit as st

PROJECT_ROOT = Path(__file__).resolve().parent.parent
SCAN_CACHE_PATH = PROJECT_ROOT / ".scan_cache.json"
DEFAULT_CACHE_TTL_SECONDS = 24 * 60 * 60  # 24 hours

_MEM_CACHE_SIG: tuple[int, int] | None = None
_MEM_CACHE_DATA: dict[str, Any] = {}


def _get_namespace() -> str:
    if st.session_state.get("demo_mode"):
        return "demo"
    user = st.session_state.get("current_user") or {}
    return user.get("id") or "default"


def _load_raw_cache() -> dict[str, Any]:
    global _MEM_CACHE_SIG, _MEM_CACHE_DATA
    try:
        stat = SCAN_CACHE_PATH.stat()
    except OSError:
        _MEM_CACHE_SIG = None
        _MEM_CACHE_DATA = {}
        return {}
    sig = (stat.st_mtime_ns, stat.st_size)
    if _MEM_CACHE_SIG == sig:
        return _MEM_CACHE_DATA
    try:
        data = json.loads(SCAN_CACHE_PATH.read_text(encoding="utf-8"))
        _MEM_CACHE_DATA = data if isinstance(data, dict) else {}
        _MEM_CACHE_SIG = sig
        return _MEM_CACHE_DATA
    except (OSError, json.JSONDecodeError):
        _MEM_CACHE_SIG = None
        _MEM_CACHE_DATA = {}
        return {}


def _save_raw_cache(data: dict[str, Any]) -> None:
    global _MEM_CACHE_SIG, _MEM_CACHE_DATA
    tmp_path = SCAN_CACHE_PATH.with_suffix(".json.tmp")
    try:
        tmp_path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        os.replace(tmp_path, SCAN_CACHE_PATH)
        stat = SCAN_CACHE_PATH.stat()
        _MEM_CACHE_SIG = (stat.st_mtime_ns, stat.st_size)
        _MEM_CACHE_DATA = data
    except OSError:
        _MEM_CACHE_SIG = None
        if tmp_path.exists():
            try:
                tmp_path.unlink()
            except OSError:
                pass


def _is_fresh(ts: float | None, ttl: int = DEFAULT_CACHE_TTL_SECONDS) -> bool:
    if not isinstance(ts, (int, float)):
        return False
    return (time.time() - ts) < ttl


def format_relative_time(ts: float | None) -> str:
    if not isinstance(ts, (int, float)):
        return ""
    elapsed = max(0, int(time.time() - ts))
    if elapsed < 60:
        return "just now"
    if elapsed < 3600:
        return f"{elapsed // 60}m ago"
    if elapsed < 86400:
        return f"{elapsed // 3600}h ago"
    return f"{elapsed // 86400}d ago"


# --- Library Overview Cache ---


def get_cached_overview(ttl: int = DEFAULT_CACHE_TTL_SECONDS) -> dict[str, Any] | None:
    data = _load_raw_cache()
    ns = _get_namespace()
    entry = (data.get(ns) or {}).get("library_overview")
    if not isinstance(entry, dict):
        return None
    if not _is_fresh(entry.get("scanned_at"), ttl):
        return None
    if "playlists" not in entry or "liked_total" not in entry:
        return None
    return entry


def save_cached_overview(playlists: list[dict], liked_total: int) -> None:
    data = _load_raw_cache()
    ns = _get_namespace()
    ns_bucket = data.setdefault(ns, {})
    ns_bucket["library_overview"] = {
        "playlists": playlists,
        "liked_total": liked_total,
        "scanned_at": time.time(),
    }
    _save_raw_cache(data)


def invalidate_cached_overview() -> None:
    data = _load_raw_cache()
    ns = _get_namespace()
    ns_bucket = data.get(ns)
    if isinstance(ns_bucket, dict) and "library_overview" in ns_bucket:
        ns_bucket.pop("library_overview", None)
        _save_raw_cache(data)


# --- Per-Page Playlist Scan Cache ---


def get_recent_scans(
    scan_type: str,
    *,
    ttl: int = DEFAULT_CACHE_TTL_SECONDS,
) -> dict[str, dict[str, Any]]:
    """Return {playlist_id: scan_entry} for all recent scans of the given scan_type."""
    data = _load_raw_cache()
    ns = _get_namespace()
    scans = ((data.get(ns) or {}).get("scans") or {}).get(scan_type) or {}
    if not isinstance(scans, dict):
        return {}
    return {
        pl_id: entry
        for pl_id, entry in scans.items()
        if isinstance(entry, dict) and _is_fresh(entry.get("scanned_at"), ttl)
    }


def get_cached_scan(
    scan_type: str,
    playlist_id: str,
    *,
    ttl: int = DEFAULT_CACHE_TTL_SECONDS,
) -> dict[str, Any] | None:
    return get_recent_scans(scan_type, ttl=ttl).get(playlist_id)


def save_scan_result(
    scan_type: str,
    playlist_id: str,
    *,
    status: str,
    track_count: int,
    results: dict[str, Any] | None = None,
) -> None:
    data = _load_raw_cache()
    ns = _get_namespace()
    scans = data.setdefault(ns, {}).setdefault("scans", {}).setdefault(scan_type, {})
    scans[playlist_id] = {
        "status": status,
        "track_count": track_count,
        "scanned_at": time.time(),
        "results": results or {},
    }
    _save_raw_cache(data)


def update_scan_status(scan_type: str, playlist_id: str, status: str) -> None:
    data = _load_raw_cache()
    ns = _get_namespace()
    scans = data.setdefault(ns, {}).setdefault("scans", {}).setdefault(scan_type, {})
    existing = scans.get(playlist_id) if isinstance(scans.get(playlist_id), dict) else {}
    existing["status"] = status
    existing["scanned_at"] = time.time()
    scans[playlist_id] = existing
    _save_raw_cache(data)


def invalidate_playlist_scans(playlist_id: str) -> None:
    """Drop cached per-page scans and track lists for a playlist whose tracks were modified."""
    data = _load_raw_cache()
    ns = _get_namespace()
    ns_bucket = data.get(ns)
    if not isinstance(ns_bucket, dict):
        return
    changed = False
    scans_by_type = ns_bucket.get("scans")
    if isinstance(scans_by_type, dict):
        for scan_bucket in scans_by_type.values():
            if isinstance(scan_bucket, dict) and playlist_id in scan_bucket:
                scan_bucket.pop(playlist_id, None)
                changed = True
    track_lists = ns_bucket.get("track_lists")
    if isinstance(track_lists, dict) and playlist_id in track_lists:
        track_lists.pop(playlist_id, None)
        changed = True
    if changed:
        _save_raw_cache(data)


# --- Track List Cache (used by Remove Songs) ---


def get_cached_tracks(
    playlist_id: str,
    *,
    ttl: int = DEFAULT_CACHE_TTL_SECONDS,
) -> dict[str, Any] | None:
    data = _load_raw_cache()
    ns = _get_namespace()
    entry = ((data.get(ns) or {}).get("track_lists") or {}).get(playlist_id)
    if not isinstance(entry, dict):
        return None
    if not _is_fresh(entry.get("scanned_at"), ttl):
        return None
    if not isinstance(entry.get("tracks"), list):
        return None
    return entry


def save_cached_tracks(
    playlist_id: str,
    tracks: list[dict],
    *,
    total: int,
    complete: bool,
) -> float:
    data = _load_raw_cache()
    ns = _get_namespace()
    scanned_at = time.time()
    track_lists = data.setdefault(ns, {}).setdefault("track_lists", {})
    track_lists[playlist_id] = {
        "tracks": tracks,
        "total": max(0, int(total)),
        "complete": bool(complete),
        "scanned_at": scanned_at,
    }
    _save_raw_cache(data)
    return scanned_at


# --- My Stats Cache ---


def get_cached_stats(
    time_range: str,
    *,
    ttl: int = DEFAULT_CACHE_TTL_SECONDS,
) -> dict[str, Any] | None:
    data = _load_raw_cache()
    ns = _get_namespace()
    entry = ((data.get(ns) or {}).get("my_stats") or {}).get(time_range)
    if not isinstance(entry, dict):
        return None
    if not _is_fresh(entry.get("scanned_at"), ttl):
        return None
    if "tracks" not in entry or "artists" not in entry:
        return None
    return entry


def save_cached_stats(
    time_range: str,
    tracks: list[dict],
    artists: list[dict],
) -> float:
    data = _load_raw_cache()
    ns = _get_namespace()
    scanned_at = time.time()
    stats_bucket = data.setdefault(ns, {}).setdefault("my_stats", {})
    stats_bucket[time_range] = {
        "tracks": tracks,
        "artists": artists,
        "scanned_at": scanned_at,
    }
    _save_raw_cache(data)
    return scanned_at


def clear_scan_cache_file() -> None:
    global _MEM_CACHE_SIG, _MEM_CACHE_DATA
    _MEM_CACHE_SIG = None
    _MEM_CACHE_DATA = {}
    if SCAN_CACHE_PATH.exists():
        try:
            SCAN_CACHE_PATH.unlink()
        except OSError:
            pass
