import streamlit as st
from core.tracks import LIKED_SONGS_PL, get_playlist_count

def _get_thumbnail_url(pl: dict) -> str | None:
    if pl.get("is_liked"):
        return None
    images = pl.get("images") or []
    if not images:
        return None
    first = images[0]
    if isinstance(first, dict):
        return first.get("url")
    return first if isinstance(first, str) else None


def _render_card_grid(
    playlists: list[dict],
    *,
    key_prefix: str,
    scanned_map: dict[str, str],
    cols_per_row: int = 2,
) -> dict | None:
    picked = None
    for i in range(0, len(playlists), cols_per_row):
        cols = st.columns(cols_per_row)
        for col, pl in zip(cols, playlists[i : i + cols_per_row]):
            status = scanned_map.get(pl["id"])
            count_text = "Your saved tracks" if pl.get("is_liked") else f"{get_playlist_count(pl)} tracks"
            subtitle = f"✓ {status}" if status else count_text
            btn_label = "Rescan" if status else "Scan"
            thumb_url = _get_thumbnail_url(pl)

            with col:
                with st.container(border=True):
                    c_img, c_meta, c_btn = st.columns([0.9, 2.6, 1.1], vertical_alignment="center")
                    with c_img:
                        if thumb_url:
                            st.image(thumb_url, width=48)
                        else:
                            icon = "&hearts;" if pl.get("is_liked") else "♪"
                            st.markdown(
                                f"<div style='width:48px;height:48px;border-radius:6px;"
                                f"display:flex;align-items:center;justify-content:center;"
                                f"background:rgba(128,128,128,0.18);font-size:1.15rem;"
                                f"line-height:1;overflow:hidden;flex-shrink:0;'>{icon}</div>",
                                unsafe_allow_html=True,
                            )
                    with c_meta:
                        st.markdown(f"**{pl['name']}**")
                        st.caption(subtitle)
                    with c_btn:
                        if st.button(
                            btn_label,
                            key=f"{key_prefix}_{pl['id']}",
                            type="secondary" if status else "primary",
                            width="stretch",
                        ):
                            picked = pl
    return picked


def render_playlist_grid(
    playlists: list[dict],
    *,
    key: str,
    scanned_map: dict[str, str],
    include_liked: bool = True,
    cols_per_row: int = 2,
) -> dict | None:
    """Render on-page playlist cards split into To Scan and Already Scanned."""
    all_playlists = ([LIKED_SONGS_PL] if include_liked else []) + playlists
    unscanned = [p for p in all_playlists if p["id"] not in scanned_map]
    done = [p for p in all_playlists if p["id"] in scanned_map]

    picked = None

    if unscanned:
        st.subheader(f"To Scan ({len(unscanned)})")
        picked = _render_card_grid(unscanned, key_prefix=f"{key}_todo", scanned_map=scanned_map, cols_per_row=cols_per_row)
    else:
        st.success(f"All {len(all_playlists)} playlists scanned this session!")

    if done:
        st.divider()
        st.subheader(f"Already Scanned ({len(done)})")
        rescan = _render_card_grid(done, key_prefix=f"{key}_done", scanned_map=scanned_map, cols_per_row=cols_per_row)
        if rescan:
            picked = rescan

    return picked
