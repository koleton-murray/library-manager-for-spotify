import html
from typing import Any, Callable

import streamlit as st

from core.scan_cache import format_relative_time, get_cached_overview
from core.tracks import LIKED_SONGS_PL, get_playlist_count

_GRID_COLS_STATE_KEY = "playlist_grid_cols"

_SPINNER_CSS = """
<style>
@keyframes slm-spin {
    to { transform: rotate(360deg); }
}
.slm-scan-loading {
    display: flex;
    align-items: center;
    justify-content: center;
    gap: 8px;
    width: 100%;
    min-height: 38px;
    padding: 0 12px;
    border-radius: 0.5rem;
    border: 1px solid rgba(128, 128, 128, 0.35);
    background: rgba(128, 128, 128, 0.14);
    font-size: 0.88rem;
    font-weight: 500;
    opacity: 0.9;
    box-sizing: border-box;
    white-space: nowrap;
}
.slm-spinner {
    width: 14px;
    height: 14px;
    border: 2px solid currentColor;
    border-top-color: transparent;
    border-radius: 50%;
    animation: slm-spin 0.7s linear infinite;
    flex-shrink: 0;
}
</style>
"""


def _get_thumbnail_url(pl: dict) -> str | None:
    if pl.get("is_liked"):
        return None
    images = pl.get("images") or []
    if not images:
        return None
    last = images[-1]
    if isinstance(last, dict):
        return last.get("url")
    return last if isinstance(last, str) else None


def _get_visibility(pl: dict) -> tuple[str, str]:
    if pl.get("is_liked"):
        return "🔒", "Private"
    if pl.get("collaborative"):
        return "🤝", "Collaborative"
    if pl.get("public"):
        return "🌐", "Public"
    return "🔒", "Private"


def _resolve_liked_total(liked_total: int | None) -> int | None:
    if liked_total is not None:
        return liked_total
    overview = st.session_state.get("library_overview") or get_cached_overview()
    if isinstance(overview, dict) and isinstance(overview.get("liked_total"), int):
        return overview["liked_total"]
    return None


def _format_scan_badge(entry: dict[str, Any] | str | None) -> str | None:
    if not entry:
        return None
    if isinstance(entry, str):
        return f"✓ {entry}"
    status = entry.get("status")
    if not status:
        return None
    rel = format_relative_time(entry.get("scanned_at"))
    return f"✓ {status} · {rel}" if rel else f"✓ {status}"


def _build_card_html(
    pl: dict,
    *,
    liked_total: int | None = None,
    scan_badge: str | None = None,
) -> str:
    thumb_url = _get_thumbnail_url(pl)
    pl_url = (pl.get("external_urls") or {}).get("spotify")
    pl_name = html.escape(pl["name"])
    vis_emoji, vis_label = _get_visibility(pl)

    if pl.get("is_liked"):
        count_text = f"{liked_total:,} tracks" if isinstance(liked_total, int) else "Your saved tracks"
    else:
        count = get_playlist_count(pl)
        count_text = f"{count:,} tracks" if isinstance(count, int) else f"{count} tracks"

    if thumb_url:
        safe_thumb = html.escape(thumb_url, quote=True)
        thumb_html = (
            f'<img src="{safe_thumb}" '
            f'style="width:44px; height:44px; object-fit:cover; border-radius:6px; flex-shrink:0; display:block;" />'
        )
    else:
        fallback_icon = "❤️" if pl.get("is_liked") else "🎵"
        thumb_html = (
            f'<div style="width:44px; height:44px; border-radius:6px; '
            f'background:rgba(128,128,128,0.16); display:flex; align-items:center; '
            f'justify-content:center; font-size:1.1rem; flex-shrink:0;">{fallback_icon}</div>'
        )

    if pl_url:
        safe_url = html.escape(pl_url, quote=True)
        title_html = (
            f'<a href="{safe_url}" target="_blank" rel="noopener noreferrer" '
            f'style="color:inherit; text-decoration:none; font-weight:600;">{pl_name}</a>'
        )
    else:
        title_html = f'<span style="font-weight:600;">{pl_name}</span>'

    badge_html = ""
    if scan_badge:
        badge_html = (
            f'<div style="font-size:0.78rem; opacity:0.75; margin-top:2px; '
            f'white-space:nowrap; overflow:hidden; text-overflow:ellipsis;">'
            f"{html.escape(scan_badge)}</div>"
        )

    return (
        f'<div style="display:flex; align-items:center; gap:12px; min-width:0;">'
        f"{thumb_html}"
        f'<div style="min-width:0; flex:1;">'
        f'<div style="line-height:1.25; white-space:nowrap; overflow:hidden; text-overflow:ellipsis;">'
        f"{title_html}</div>"
        f'<div style="font-size:0.82rem; opacity:0.68; margin-top:2px; '
        f'white-space:nowrap; overflow:hidden; text-overflow:ellipsis;">'
        f"{vis_emoji} {vis_label} &middot; {html.escape(count_text)}</div>"
        f"{badge_html}"
        f"</div>"
        f"</div>"
    )


def _render_action_control(
    pl: dict,
    *,
    button_key: str,
    label: str,
    is_rescan: bool,
    scanning_id: str | None,
    on_action_click: Callable[[dict, bool], None] | None,
) -> bool:
    is_this_scanning = scanning_id == pl["id"]
    if is_this_scanning:
        st.html(
            '<div class="slm-scan-loading">'
            '<span class="slm-spinner"></span>'
            "<span>Scanning...</span>"
            "</div>"
        )
        return False

    kwargs: dict[str, Any] = {
        "key": button_key,
        "type": "secondary" if is_rescan else "primary",
        "disabled": scanning_id is not None,
        "width": "stretch",
    }
    if on_action_click is not None:
        kwargs["on_click"] = on_action_click
        kwargs["args"] = (pl, is_rescan)

    return st.button(label, **kwargs)


def _render_card_grid(
    playlists: list[dict],
    *,
    key_prefix: str,
    cols_per_row: int,
    action_label: str | None = None,
    rescan_label: str = "Rescan",
    scanned_map: dict[str, dict[str, Any] | str] | None = None,
    liked_total: int | None = None,
    scanning_id: str | None = None,
    on_action_click: Callable[[dict, bool], None] | None = None,
) -> tuple[dict, bool] | None:
    picked: tuple[dict, bool] | None = None
    scanned_map = scanned_map or {}

    for i in range(0, len(playlists), cols_per_row):
        cols = st.columns(cols_per_row)
        for col, pl in zip(cols, playlists[i : i + cols_per_row]):
            scan_entry = scanned_map.get(pl["id"])
            scan_badge = _format_scan_badge(scan_entry)
            is_rescan = scan_entry is not None
            card_html = _build_card_html(
                pl,
                liked_total=liked_total,
                scan_badge=scan_badge,
            )

            with col:
                with st.container(border=True):
                    if not action_label:
                        st.html(card_html)
                    else:
                        btn_label = rescan_label if is_rescan else action_label
                        btn_key = f"{key_prefix}_{pl['id']}"

                        if cols_per_row >= 3:
                            st.html(card_html)
                            clicked = _render_action_control(
                                pl,
                                button_key=btn_key,
                                label=btn_label,
                                is_rescan=is_rescan,
                                scanning_id=scanning_id,
                                on_action_click=on_action_click,
                            )
                        else:
                            ratios = [5.0, 1.3] if cols_per_row == 1 else [2.8, 1.35]
                            c_info, c_btn = st.columns(ratios, vertical_alignment="center")
                            with c_info:
                                st.html(card_html)
                            with c_btn:
                                clicked = _render_action_control(
                                    pl,
                                    button_key=btn_key,
                                    label=btn_label,
                                    is_rescan=is_rescan,
                                    scanning_id=scanning_id,
                                    on_action_click=on_action_click,
                                )

                        if clicked:
                            picked = (pl, is_rescan)
    return picked


def _render_grid_toolbar(key: str, default_cols: int = 3) -> int:
    widget_key = f"{key}_grid_cols"
    if widget_key not in st.session_state:
        st.session_state[widget_key] = st.session_state.get(_GRID_COLS_STATE_KEY, default_cols)

    def _sync_cols():
        val = st.session_state.get(widget_key)
        if val in (1, 2, 3):
            st.session_state[_GRID_COLS_STATE_KEY] = val

    c_legend, c_toggle = st.columns([3, 1.6], vertical_alignment="center")
    with c_legend:
        st.caption("🌐 Public  •  🔒 Private  •  🤝 Collaborative")
    with c_toggle:
        selected = st.segmented_control(
            "Columns",
            options=[1, 2, 3],
            format_func=lambda n: f"{n} col" if n == 1 else f"{n} cols",
            key=widget_key,
            on_change=_sync_cols,
            label_visibility="collapsed",
        )
    cols = selected if selected in (1, 2, 3) else st.session_state.get(_GRID_COLS_STATE_KEY, default_cols)
    st.session_state[_GRID_COLS_STATE_KEY] = cols
    return cols


def render_playlist_grid(
    playlists: list[dict],
    *,
    key: str,
    action_label: str | None = None,
    rescan_label: str = "Rescan",
    scanned_map: dict[str, dict[str, Any] | str] | None = None,
    include_liked: bool = False,
    liked_total: int | None = None,
    default_cols: int = 3,
    scanning_id: str | None = None,
    on_action_click: Callable[[dict, bool], None] | None = None,
    hide_scanned_in_expander: bool = True,
) -> tuple[dict, bool] | None:
    """Unified playlist card grid with column switcher (1/2/3), visibility, track count, and optional action button."""
    if action_label:
        st.html(_SPINNER_CSS)

    cols_per_row = _render_grid_toolbar(key, default_cols=default_cols)
    resolved_liked_total = _resolve_liked_total(liked_total) if include_liked else None
    all_playlists = ([LIKED_SONGS_PL] if include_liked else []) + playlists

    if scanned_map is None:
        return _render_card_grid(
            all_playlists,
            key_prefix=f"{key}_all",
            cols_per_row=cols_per_row,
            action_label=action_label,
            rescan_label=rescan_label,
            liked_total=resolved_liked_total,
            scanning_id=scanning_id,
            on_action_click=on_action_click,
        )

    unscanned = [p for p in all_playlists if p["id"] not in scanned_map]
    done = [p for p in all_playlists if p["id"] in scanned_map]
    done_ids = {p["id"] for p in done}

    picked: tuple[dict, bool] | None = None

    if unscanned:
        st.subheader(f"To Scan ({len(unscanned)})")
        picked = _render_card_grid(
            unscanned,
            key_prefix=f"{key}_todo",
            cols_per_row=cols_per_row,
            action_label=action_label,
            rescan_label=rescan_label,
            scanned_map=scanned_map,
            liked_total=resolved_liked_total,
            scanning_id=scanning_id,
            on_action_click=on_action_click,
        )
    else:
        st.success(f"All {len(all_playlists)} playlists were recently scanned!")

    if done:
        if hide_scanned_in_expander:
            with st.expander(
                f"Recently Scanned ({len(done)}) — expand to rescan",
                expanded=scanning_id in done_ids,
            ):
                rescan = _render_card_grid(
                    done,
                    key_prefix=f"{key}_done",
                    cols_per_row=cols_per_row,
                    action_label=action_label,
                    rescan_label=rescan_label,
                    scanned_map=scanned_map,
                    liked_total=resolved_liked_total,
                    scanning_id=scanning_id,
                    on_action_click=on_action_click,
                )
                if rescan:
                    picked = rescan
        else:
            st.divider()
            st.subheader(f"Recently Scanned ({len(done)})")
            rescan = _render_card_grid(
                done,
                key_prefix=f"{key}_done",
                cols_per_row=cols_per_row,
                action_label=action_label,
                rescan_label=rescan_label,
                scanned_map=scanned_map,
                liked_total=resolved_liked_total,
                scanning_id=scanning_id,
                on_action_click=on_action_click,
            )
            if rescan:
                picked = rescan

    return picked
