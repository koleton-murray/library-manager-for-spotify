import os
from pathlib import Path
import streamlit as st
from dotenv import load_dotenv
import spotipy
from spotipy.oauth2 import SpotifyOAuth, SpotifyOauthError
from spotipy.exceptions import SpotifyException
from core.mock_spotify import MockSpotifyClient
from dotenv import load_dotenv, set_key

PROJECT_ROOT = Path(__file__).resolve().parent.parent
ENV_PATH = PROJECT_ROOT / ".env"
CACHE_PATH = PROJECT_ROOT / ".cache"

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
            load_dotenv(ENV_PATH, override=True)
            st.session_state.pop("current_user", None)
            st.rerun()

    if st.button("Use Demo Mode Instead", width="stretch"):
        st.session_state.demo_mode = True
        st.session_state.demo_reason = "Manual Demo Mode (Auth skipped)"
        st.session_state.pop("current_user", None)
        st.rerun()

    st.stop()

def get_spotify_client():
    if st.session_state.get("demo_mode"):
        return MockSpotifyClient()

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
    return spotipy.Spotify(auth_manager=auth_manager, retries=0)


def get_current_user(sp):
    if "current_user" in st.session_state:
        return st.session_state.current_user

    try:
        st.session_state.current_user = sp.current_user()
    except SpotifyOauthError as e:
        render_auth_error(str(e))
    except SpotifyException as e:
        st.session_state.demo_mode = True
        st.session_state.demo_reason = f"HTTP {e.http_status}: {e.reason or 'Spotify API unavailable'}"
        mock = MockSpotifyClient()
        st.session_state.current_user = mock.current_user()
        st.rerun()

    return st.session_state.current_user


def clear_credentials() -> None:
    if CACHE_PATH.exists():
        CACHE_PATH.unlink()
    if ENV_PATH.exists():
        ENV_PATH.unlink()

    for key in ("SPOTIPY_CLIENT_ID", "SPOTIPY_CLIENT_SECRET", "SPOTIPY_REDIRECT_URI"):
        os.environ.pop(key, None)

    st.session_state.clear()
