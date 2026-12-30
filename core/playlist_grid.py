import streamlit as st
from core.tracks import get_playlist_count

LIKED_SONGS_PL = {
    "id": "__liked_songs__",
    "name": "❤️ Liked Songs",
    "is_liked": True,
}


def _render_card_grid(playlists: list[dict], *, key_prefix: str, scanned_map: dict[str, str], cols_per_row: int = 2) -> dict | None:
    picked = None
    for i in range(0, len(playlists), cols_per_row):
        cols = st.columns(cols_per_row)
        for col, pl in zip(cols, playlists[i : i + cols_per_row]):
            status = scanned_map.get(pl["id"])
            count_text = "Your saved tracks" if pl.get("is_liked") else f"{get_playlist_count(pl)} tracks"
            subtitle = f"✓ {status}" if status else count_text
            btn_label = "Rescan" if status else "Scan"

            with col:
                with st.container(border=True):
                    c1, c2 = st.columns([3, 1], vertical_alignment="center")
                    with c1:
                        st.markdown(f"**{pl['name']}**")
                        st.caption(subtitle)
                    with c2:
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
