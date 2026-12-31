from datetime import datetime
import os
from pathlib import Path
import time

from dotenv import load_dotenv, set_key
import spotipy
from spotipy.exceptions import SpotifyException
from spotipy.oauth2 import SpotifyOAuth, SpotifyOauthError
import streamlit as st

from core.mock_spotify import MockSpotifyClient

PROJECT_ROOT = Path(__file__).resolve().parent.parent
ENV_PATH = PROJECT_ROOT / ".env"
CACHE_PATH = PROJECT_ROOT / ".cache"
RATE_LIMIT_PATH = PROJECT_ROOT / ".rate_limit_reset"

load_dotenv(ENV_PATH, override=True)

ALL_SCOPES = " ".join([
    "user-library-read",
    "user-library-modify",
    "playlist-read-private",
    "playlist-read-collaborative",
    "playlist-modify-private",
    "playlist-modify-public",
    "user-top-read",
])


def _is_placeholder(value: str | None) -> bool:
    if not value or not value.strip():
        return True
    lowered = value.strip().lower()
    return lowered.startswith("your_") or lowered in {"changeme", "replace_me"}


def record_rate_limit(exc: SpotifyException) -> float:
    headers = getattr(exc, "headers", None) or {}
    retry_after = headers.get("Retry-After") or headers.get("retry-after")
    # Fallback to 24h if Spotify omits the header
    wait_seconds = int(retry_after) if retry_after and str(retry_after).isdigit() else 86400
    reset_at = time.time() + wait_seconds

    st.session_state["rate_limit_reset_at"] = reset_at
    RATE_LIMIT_PATH.write_text(str(reset_at))
    return reset_at


def get_rate_limit_reset() -> float | None:
    if "rate_limit_reset_at" in st.session_state:
        return st.session_state["rate_limit_reset_at"]
    if RATE_LIMIT_PATH.exists():
        try:
            reset_at = float(RATE_LIMIT_PATH.read_text().strip())
            st.session_state["rate_limit_reset_at"] = reset_at
            return reset_at
        except ValueError:
            pass
    return None


def clear_rate_limit() -> None:
    st.session_state.pop("rate_limit_reset_at", None)
    if RATE_LIMIT_PATH.exists():
        RATE_LIMIT_PATH.unlink()


@st.fragment(run_every="1s")
def _render_rate_limit_countdown() -> None:
    reset_at = get_rate_limit_reset()
    remaining = int(reset_at - time.time()) if reset_at else 0

    if reset_at and remaining > 0:
        hrs, rem = divmod(remaining, 3600)
        mins, secs = divmod(rem, 60)
        reset_clock = datetime.fromtimestamp(reset_at).strftime("%I:%M %p").lstrip("0")
        st.warning(
            f"Your Spotify API limit resets in **{hrs:02d}h {mins:02d}m {secs:02d}s** "
            f"(around **{reset_clock}**)."
        )
    elif reset_at and remaining <= 0:
        st.success("Your rate limit window should be clear now—try reconnecting below.")


def render_auth_error(error_msg: str) -> None:
    st.error("**Spotify Authentication Required**")
    st.warning(
        "Your Spotify Client ID or Client Secret is missing, invalid, or outdated."
        f"\n\n**Details:** `{error_msg}`"
    )

    st.markdown(
        """
        Grab your credentials from the [Spotify Developer Dashboard](https://developer.spotify.com/dashboard)
        → select your app → **Settings**, and paste them below:
        """
    )

    with st.form("spotify_credentials_form"):
        current_id = os.getenv("SPOTIPY_CLIENT_ID") or ""
        client_id = st.text_input(
            "Client ID",
            value="" if _is_placeholder(current_id) else current_id,
            placeholder="Paste your Spotify Client ID",
        )
        client_secret = st.text_input(
            "Client Secret",
            type="password",
            placeholder="Paste your Spotify Client Secret",
        )
        submitted = st.form_submit_button("Save & Connect", type="primary", width="stretch")

    if submitted:
        if not client_id.strip() or not client_secret.strip():
            st.error("Both Client ID and Client Secret are required.")
        else:
            if not ENV_PATH.exists():
                ENV_PATH.touch()
            set_key(str(ENV_PATH), "SPOTIPY_CLIENT_ID", client_id.strip())
            set_key(str(ENV_PATH), "SPOTIPY_CLIENT_SECRET", client_secret.strip())
            if not os.getenv("SPOTIPY_REDIRECT_URI"):
                set_key(str(ENV_PATH), "SPOTIPY_REDIRECT_URI", "http://127.0.0.1:8888/callback")

            if CACHE_PATH.exists():
                CACHE_PATH.unlink()
            clear_rate_limit()
            load_dotenv(ENV_PATH, override=True)
            st.session_state.pop("_spotify_client", None)
            st.session_state.pop("current_user", None)
            st.rerun()

    if st.button("Use Demo Mode Instead", width="stretch"):
        st.session_state.demo_mode = True
        st.session_state.demo_reason = "Manual Demo Mode (Auth skipped)"
        st.session_state.pop("current_user", None)
        st.rerun()

    st.stop()


def render_api_error(reason: str, is_rate_limit: bool = False) -> None:
    if is_rate_limit:
        st.error("**Spotify API Rate Limit Reached**")
        _render_rate_limit_countdown()
        st.markdown(
            "Spotify enforces a strict 24-hour API quota for personal apps. "
            "While you wait for it to reset, would you like to preview what the app looks like using sample data?"
        )
    else:
        st.error("**Couldn't Connect to Spotify**")
        st.warning(f"**Details:** `{reason}`")
        st.markdown("Would you like to retry or preview the app in Demo Mode?")

    col_secondary, col_primary = st.columns(2)
    with col_secondary:
        if st.button("Preview in Demo Mode", width="stretch"):
            st.session_state.demo_mode = True
            st.session_state.demo_reason = reason
            st.session_state.pop("current_user", None)
            st.rerun()
    with col_primary:
        if st.button("Retry Connection", type="primary", width="stretch"):
            clear_rate_limit()
            st.session_state.pop("current_user", None)
            st.rerun()


    st.stop()


def get_spotify_client():
    if st.session_state.get("demo_mode"):
        return MockSpotifyClient()

    cached_client = st.session_state.get("_spotify_client")
    if cached_client is not None:
        return cached_client

    load_dotenv(ENV_PATH, override=True)
    client_id = os.getenv("SPOTIPY_CLIENT_ID")
    client_secret = os.getenv("SPOTIPY_CLIENT_SECRET")

    if _is_placeholder(client_id) or _is_placeholder(client_secret):
        render_auth_error("SPOTIPY_CLIENT_ID or SPOTIPY_CLIENT_SECRET is missing in .env")

    auth_manager = SpotifyOAuth(
        client_id=client_id,
        client_secret=client_secret,
        redirect_uri=os.getenv("SPOTIPY_REDIRECT_URI", "http://127.0.0.1:8888/callback"),
        scope=ALL_SCOPES,
        cache_path=str(CACHE_PATH),
    )
    client = spotipy.Spotify(auth_manager=auth_manager, retries=0)
    st.session_state["_spotify_client"] = client
    return client


def get_current_user(sp):
    if "current_user" in st.session_state:
        return st.session_state.current_user

    # Avoid burning an API call if we already know we're rate-limited
    if not st.session_state.get("demo_mode"):
        reset_at = get_rate_limit_reset()
        if reset_at and reset_at > time.time():
            render_api_error("HTTP 429: Rate limit active", is_rate_limit=True)

    try:
        st.session_state.current_user = sp.current_user()
        if not st.session_state.get("demo_mode"):
            clear_rate_limit()
    except SpotifyOauthError as e:
        render_auth_error(str(e))
    except SpotifyException as e:
        is_429 = e.http_status == 429
        if is_429:
            record_rate_limit(e)
        reason = f"HTTP {e.http_status}: {e.reason or 'Spotify API unavailable'}"
        render_api_error(reason, is_rate_limit=is_429)

    return st.session_state.current_user


def clear_credentials() -> None:
    from core.scan_cache import clear_scan_cache_file

    if CACHE_PATH.exists():
        CACHE_PATH.unlink()
    if ENV_PATH.exists():
        ENV_PATH.unlink()
    clear_rate_limit()
    clear_scan_cache_file()

    for key in ("SPOTIPY_CLIENT_ID", "SPOTIPY_CLIENT_SECRET", "SPOTIPY_REDIRECT_URI"):
        os.environ.pop(key, None)

    st.session_state.clear()
