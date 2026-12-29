# 🎵 Spotify Library Manager

A local Streamlit web app for cleaning, organizing, backing up, and exploring your Spotify library using the Spotify Web API (`spotipy`).

## Features

### Insights
* **My Stats:** View your top 10, 25, 50, or 99 tracks and artists across 1 Month, 6 Months, and 1 Year, with artist/decade breakdowns and one-click playlist snapshots.

### Between Playlists
* **Sync Liked Songs:** Mirror your Liked Songs into a shareable playlist.
* **Copy Songs:** Copy unique tracks from one playlist into another without adding duplicates.
* **Remove Shared Songs:** Strip tracks from one playlist if they already exist in another.

### Single Playlist
* **Remove Duplicate Songs:** Detect and clean duplicate tracks inside any playlist.
* **Remove Unavailable Songs:** Clear out grayed-out or region-restricted tracks.

### Manage & Backup
* **Playlist Editor:** Edit names and descriptions, toggle visibility, or clean up empty playlists.
* **Export Playlists:** Back up playlists to CSV or JSON (automatically bundled into a ZIP for multiple playlists).
* **Import Playlist:** Restore from a CSV/JSON backup or paste a list of songs to match and import.

---

## Setup

### 1. Create a Spotify Developer App
1. Go to the [Spotify Developer Dashboard](https://developer.spotify.com/dashboard) and click **Create app**.
2. Fill in the app details:
   * **App name:** `Spotify Library Manager` (or any name you like)
   * **App description:** `Personal Streamlit app for managing Spotify playlists and viewing listening stats.`
   * **Website:** Leave blank
   * **Redirect URI:** `http://127.0.0.1:8888/callback`
3. Under **Which API/SDKs are you planning to use?**, select **Web API**.
4. Save the app, then copy your **Client ID** and **Client Secret**.

### 2. Install & Configure
```bash
git clone [https://github.com/](https://github.com/)koleton-murray/spotify-library-manager.git
cd spotify-library-manager

python3 -m venv .venv
source .venv/bin/activate  # On Windows: .venv\Scripts\activate

pip install -r requirements.txt
cp .env.example .env

Open `.env` and paste your `SPOTIPY_CLIENT_ID` and `SPOTIPY_CLIENT_SECRET`.

### 3. Run the App
```bash
streamlit run app.py
```

The first time you run the app, a browser tab will open to authorize your Spotify account. Spotipy caches your token locally in `.cache`.

---

## API Rate Limits & Demo Mode
Spotify Development Mode apps enforce a rolling 24-hour API quota. This app caches your profile, playlists, and top-item data in `st.session_state` to minimize requests. If you ever hit a `429 QUOTA_EXCEEDED` error, the app automatically falls back to **Demo Mode** with sample data so you can still browse the UI, with a **Retry Live** button in the banner.

---

## Project Structure
```text
├── .streamlit/
│   └── config.toml          # Minimal toolbar config
├── core/
│   ├── auth.py              # Spotify OAuth, user caching, & Demo Mode fallback
│   ├── mock_spotify.py      # Offline dummy client for Demo Mode
│   └── tracks.py            # Shared playlist & track helpers
├── pages/
│   ├── my_stats.py
│   ├── sync_liked_songs.py
│   ├── copy_songs.py
│   ├── remove_shared_songs.py
│   ├── dedup_playlists.py
│   ├── clean_unavailable.py
│   ├── playlist_editor.py
│   ├── export_playlists.py
│   └── import_playlist.py
├── app.py                   # Entry point, navigation, & Library Overview
├── .env.example
├── .gitignore
└── requirements.txt
```
