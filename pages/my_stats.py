from collections import Counter
from datetime import datetime
import html
import pandas as pd
import streamlit as st
from core.auth import get_current_user, get_spotify_client
from core.library import refresh_playlists
from core.loading import loading_task, queue_toast, run_in_batches
from core.scan_cache import (
    format_relative_time,
    get_cached_stats,
    save_cached_stats,
)
from core.tracks import format_duration

st.html("""
<style>
a.sp-link { color: inherit; text-decoration: none; }
a.sp-link:hover { text-decoration: underline; }
</style>
""")

sp = get_spotify_client()
user = get_current_user(sp)

header_cols = st.columns([4, 1], vertical_alignment="center")
with header_cols[0]:
    st.title(":material/bar_chart: My Stats")
with header_cols[1]:
    refresh_clicked = st.button("↻ Refresh", width="stretch", help="Refresh the selected time range")
st.markdown(
    "Explore your most-played tracks and artists, see listening breakdowns, and save snapshots "
    "straight to a Spotify playlist."
)
st.caption(
    "Note: Spotify only provides data across these three fixed time ranges and does not expose exact play counts."
)

TIME_RANGES = {
    "1 Month": "short_term",
    "6 Months": "medium_term",
    "1 Year": "long_term",
}


def fetch_top_items(fetch_fn, limit, time_range):
    """Fetch up to 99 items using Spotify's max offset (49) when limit > 50."""
    first_batch = fetch_fn(limit=min(limit, 50), offset=0, time_range=time_range).get("items", [])
    if limit <= 50 or len(first_batch) < 50:
        return first_batch[:limit]

    second_batch = fetch_fn(limit=50, offset=49, time_range=time_range).get("items", [])
    seen = {item["id"] for item in first_batch if item.get("id")}
    combined = list(first_batch)
    for item in second_batch:
        if item.get("id") not in seen:
            combined.append(item)
            seen.add(item.get("id"))
    return combined[:limit]


def format_total_runtime(total_ms):
    total_mins = total_ms // 60000
    hours, mins = divmod(total_mins, 60)
    return f"{hours}h {mins}m" if hours else f"{mins}m"


def _trim_track(t: dict) -> dict:
    album = t.get("album") or {}
    imgs = album.get("images") or []
    return {
        "id": t.get("id"),
        "uri": t.get("uri"),
        "name": t.get("name", ""),
        "duration_ms": t.get("duration_ms", 0),
        "external_urls": {"spotify": (t.get("external_urls") or {}).get("spotify")}
        if (t.get("external_urls") or {}).get("spotify")
        else {},
        "artists": [
            {
                "id": a.get("id"),
                "name": a.get("name", ""),
                "external_urls": {"spotify": (a.get("external_urls") or {}).get("spotify")}
                if (a.get("external_urls") or {}).get("spotify")
                else {},
            }
            for a in (t.get("artists") or [])
        ],
        "album": {
            "id": album.get("id"),
            "name": album.get("name", ""),
            "release_date": album.get("release_date", ""),
            "images": [imgs[-1]] if imgs else [],
        },
    }


def _trim_artist(a: dict) -> dict:
    imgs = a.get("images") or []
    return {
        "id": a.get("id"),
        "name": a.get("name", ""),
        "external_urls": {"spotify": (a.get("external_urls") or {}).get("spotify")}
        if (a.get("external_urls") or {}).get("spotify")
        else {},
        "images": [imgs[-1]] if imgs else [],
    }


def _fetch_and_cache_stats(range_label: str, time_range: str) -> tuple[list[dict], list[dict], float]:
    with loading_task(
        f"Loading your {range_label.lower()} stats...",
        done_label=f"Loaded {range_label.lower()} stats",
    ) as task:
        task.write("Fetching top tracks from Spotify...")
        raw_tracks = fetch_top_items(sp.current_user_top_tracks, 99, time_range)
        task.write("Fetching top artists from Spotify...")
        raw_artists = fetch_top_items(sp.current_user_top_artists, 99, time_range)
        all_tracks = [_trim_track(t) for t in raw_tracks]
        all_artists = [_trim_artist(a) for a in raw_artists]
        scanned_at = save_cached_stats(time_range, all_tracks, all_artists)
    return all_tracks, all_artists, scanned_at


# --- Top Controls ---
c1, c2, c3 = st.columns([1.6, 1.4, 2.2])
with c1:
    limit = st.segmented_control("Top", [10, 25, 50, 99], default=10) or 10
with c2:
    view_mode = st.segmented_control("Type", ["Tracks", "Artists"], default="Tracks") or "Tracks"
with c3:
    range_label = st.segmented_control(
        "Time range",
        list(TIME_RANGES.keys()),
        default="1 Month",
        key="my_stats_range_label",
    ) or "1 Month"

time_range = TIME_RANGES[range_label]
cache_key = f"top_data_{time_range}"

if refresh_clicked:
    st.session_state[cache_key] = _fetch_and_cache_stats(range_label, time_range)
    queue_toast(f"Refreshed {range_label.lower()} stats!", icon="✅")
    st.rerun()

if cache_key not in st.session_state:
    cached = get_cached_stats(time_range)
    if cached:
        st.session_state[cache_key] = (
            cached["tracks"],
            cached["artists"],
            cached.get("scanned_at"),
        )
    else:
        st.session_state[cache_key] = _fetch_and_cache_stats(range_label, time_range)

all_tracks, all_artists, scanned_at = st.session_state[cache_key]
last_refreshed = format_relative_time(scanned_at)
if last_refreshed:
    st.caption(f"Cached {range_label.lower()} stats · last refreshed {last_refreshed}")

top_tracks = all_tracks[:limit]
top_artists = all_artists[:limit]

# ==============================================================================
# TRACKS VIEW
# ==============================================================================
if view_mode == "Tracks":
    if not top_tracks:
        st.info("Not enough listening history for this time range yet.")
        st.stop()

    durations = [t.get("duration_ms", 0) for t in top_tracks]
    total_ms = sum(durations)
    avg_ms = total_ms // len(durations)

    artist_counts = Counter(
        t["artists"][0]["name"] for t in top_tracks if t.get("artists")
    )
    unique_albums = len({
        (t.get("album") or {}).get("id")
        for t in top_tracks
        if (t.get("album") or {}).get("id")
    })

    years = []
    for t in top_tracks:
        rd = (t.get("album") or {}).get("release_date", "")
        if len(rd) >= 4 and rd[:4].isdigit():
            years.append(int(rd[:4]))

    # --- Summary Stats ---
    m1, m2, m3, m4 = st.columns(4)
    m1.metric("Unique Artists", len(artist_counts))
    m2.metric("Unique Albums", unique_albums)
    m3.metric("Avg Song Length", format_duration(avg_ms))
    m4.metric("Total Runtime", format_total_runtime(total_ms))

    # --- Charts ---
    st.divider()
    chart_col1, chart_col2 = st.columns(2)

    with chart_col1:
        st.subheader("Top Artists in Your Tracks")
        top_10_artists = artist_counts.most_common(10)
        if top_10_artists:
            df_artists = pd.DataFrame(top_10_artists, columns=["Artist", "Tracks"])
            st.bar_chart(df_artists, x="Artist", y="Tracks", horizontal=True, sort="-Tracks")

    with chart_col2:
        st.subheader("Release Decades")
        if years:
            decades = Counter(f"{(y // 10) * 10}s" for y in years)
            df_decades = pd.DataFrame(decades.most_common(), columns=["Decade", "Tracks"])
            st.bar_chart(df_decades, x="Decade", y="Tracks", sort="-Tracks")

    # --- Track List ---
    st.divider()
    st.subheader(f"Top {len(top_tracks)} Tracks")
    st.caption("Ranked from most-played to least-played in this time range.")

    for idx, t in enumerate(top_tracks, 1):
        imgs = (t.get("album") or {}).get("images") or []
        thumb = imgs[-1]["url"] if imgs else None
        name = html.escape(t["name"])
        track_url = (t.get("external_urls") or {}).get("spotify")
        title_html = (
            f'<a class="sp-link" href="{track_url}" target="_blank" rel="noopener noreferrer">{name}</a>'
            if track_url
            else name
        )

        artist_links = []
        for a in (t.get("artists") or []):
            a_name = html.escape(a["name"])
            a_url = (a.get("external_urls") or {}).get("spotify")
            if a_url:
                artist_links.append(
                    f'<a class="sp-link" href="{a_url}" target="_blank" rel="noopener noreferrer">{a_name}</a>'
                )
            else:
                artist_links.append(a_name)
        artists_html = ", ".join(artist_links)

        album = html.escape((t.get("album") or {}).get("name", ""))
        year = ((t.get("album") or {}).get("release_date") or "")[:4]
        length = format_duration(t.get("duration_ms", 0))

        cover_html = (
            f'<img src="{thumb}" style="width:42px; height:42px; object-fit:cover; border-radius:4px; flex-shrink:0; display:block;" />'
            if thumb
            else '<div style="width:42px; height:42px; border-radius:4px; background:rgba(255,255,255,0.08); display:flex; align-items:center; justify-content:center; flex-shrink:0;">🎵</div>'
        )
        meta = f"{artists_html}  •  {album} ({year})  •  {length}" if year else f"{artists_html}  •  {album}  •  {length}"

        with st.container(border=True):
            st.html(
                f"""
                <div style="display:flex; align-items:center; justify-content:space-between; gap:14px;">
                    <div style="display:flex; align-items:center; gap:14px; min-width:0;">
                        {cover_html}
                        <div style="min-width:0;">
                            <div style="font-weight:600; line-height:1.25;">{title_html}</div>
                            <div style="font-size:0.85rem; opacity:0.65; margin-top:2px;">{meta}</div>
                        </div>
                    </div>
                    <div style="font-weight:600; opacity:0.8; flex-shrink:0;">#{idx}</div>
                </div>
                """
            )

    # --- Save as Playlist ---
    st.divider()
    today = datetime.now().strftime("%-m/%-d/%Y")
    default_pl_name = f"Top Tracks — {range_label} ({today})"

    with st.expander("💾 Save these Top Tracks as a Spotify Playlist", expanded=False):
        pl_name = st.text_input("Playlist name", value=default_pl_name).strip()
        make_public = st.checkbox("Make playlist public", value=False)
        if st.button(
            f"Create '{pl_name}' ({len(top_tracks)} songs)",
            type="primary",
            disabled=not pl_name,
            width="stretch",
            key="stats_create_pl_btn",
        ):
            with loading_task(
                f"Creating '{pl_name}'...",
                done_label=f"Created '{pl_name}'!",
                expanded=True,
            ) as task:
                task.write("Creating playlist on Spotify...")
                created = sp.user_playlist_create(
                    user["id"],
                    name=pl_name,
                    public=make_public,
                    description=f"My top {len(top_tracks)} Spotify tracks ({range_label}) — saved {today}.",
                )
                uris = [t["uri"] for t in top_tracks if t.get("uri")]
                run_in_batches(
                    uris,
                    batch_size=100,
                    action=lambda chunk: sp.playlist_add_items(created["id"], chunk),
                    label=f"Adding tracks to '{pl_name}'",
                )
                task.write("Refreshing your playlist library...")
                refresh_playlists(sp)

            queue_toast(f"Saved '{pl_name}' ({len(uris)} songs) to your library!", icon="✅")
            st.rerun()

# ==============================================================================
# ARTISTS VIEW
# ==============================================================================
else:
    if not top_artists:
        st.info("Not enough listening history for this time range yet.")
        st.stop()

    track_artist_counts = Counter(
        a["name"] for t in top_tracks for a in (t.get("artists") or [])
    )

    overlap_data = [
        (a["name"], track_artist_counts[a["name"]])
        for a in top_artists
        if track_artist_counts[a["name"]] > 0
    ]
    overlap_data.sort(key=lambda x: x[1], reverse=True)

    # --- Chart ---
    if overlap_data:
        st.divider()
        st.subheader(f"Songs in Your Top {len(top_tracks)} Tracks")
        df_overlap = pd.DataFrame(overlap_data[:10], columns=["Artist", "Tracks"])
        st.bar_chart(df_overlap, x="Artist", y="Tracks", horizontal=True, sort="-Tracks")

    # --- Artist List ---
    st.divider()
    st.subheader(f"Top {len(top_artists)} Artists")
    st.caption("Ranked from most-played to least-played in this time range.")

    for idx, a in enumerate(top_artists, 1):
        imgs = a.get("images") or []
        thumb = imgs[-1]["url"] if imgs else None
        name = html.escape(a["name"])
        artist_url = (a.get("external_urls") or {}).get("spotify")
        name_html = (
            f'<a class="sp-link" href="{artist_url}" target="_blank" rel="noopener noreferrer">{name}</a>'
            if artist_url
            else name
        )
        song_count = track_artist_counts.get(a["name"], 0)

        avatar_html = (
            f'<img src="{thumb}" style="width:42px; height:42px; object-fit:cover; border-radius:50%; flex-shrink:0; display:block;" />'
            if thumb
            else '<div style="width:42px; height:42px; border-radius:50%; background:rgba(255,255,255,0.08); display:flex; align-items:center; justify-content:center; flex-shrink:0;">🎵</div>'
        )
        if song_count:
            plural = "track" if song_count == 1 else "tracks"
            sub_html = f'<div style="font-size:0.85rem; opacity:0.65; margin-top:2px;">{song_count} {plural} in your Top {len(top_tracks)}</div>'
        else:
            sub_html = ""

        with st.container(border=True):
            st.html(
                f"""
                <div style="display:flex; align-items:center; justify-content:space-between; gap:14px;">
                    <div style="display:flex; align-items:center; gap:14px; min-width:0;">
                        {avatar_html}
                        <div style="min-width:0;">
                            <div style="font-weight:600; line-height:1.25;">{name_html}</div>
                            {sub_html}
                        </div>
                    </div>
                    <div style="font-weight:600; opacity:0.8; flex-shrink:0;">#{idx}</div>
                </div>
                """
            )
