import os
import streamlit as st
from dotenv import load_dotenv
import spotipy
from spotipy.oauth2 import SpotifyOAuth
from spotipy.exceptions import SpotifyException
from core.mock_spotify import MockSpotifyClient

load_dotenv()

ALL_SCOPES = " ".join([
    "user-library-read",
    "user-library-modify",
    "playlist-read-private",
    "playlist-read-collaborative",
    "playlist-modify-private",
    "playlist-modify-public",
    "user-top-read",
])

def get_spotify_client():
    if st.session_state.get("demo_mode"):
        return MockSpotifyClient()

    auth_manager = SpotifyOAuth(
        client_id=os.getenv("SPOTIPY_CLIENT_ID"),
        client_secret=os.getenv("SPOTIPY_CLIENT_SECRET"),
        redirect_uri=os.getenv("SPOTIPY_REDIRECT_URI", "http://127.0.0.1:8888/callback"),
        scope=ALL_SCOPES,
    )
    return spotipy.Spotify(auth_manager=auth_manager, retries=0)

def get_current_user(sp):
    if "current_user" in st.session_state:
        return st.session_state.current_user

    try:
        st.session_state.current_user = sp.current_user()
    except SpotifyException as e:
        st.session_state.demo_mode = True
        st.session_state.demo_reason = f"HTTP {e.http_status}: {e.reason or 'Spotify API unavailable'}"
        mock = MockSpotifyClient()
        st.session_state.current_user = mock.current_user()
        st.rerun()

    return st.session_state.current_user
