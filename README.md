<p align="center">
  <img src="assets/icon.png" alt="Spotify Library Manager Icon" width="120" />
</p>

# 🎵 Spotify Library Manager

A local Streamlit desktop and web app for cleaning, organizing, backing up, and exploring your Spotify library using the Spotify Web API (`spotipy`). Built primarily for **macOS** (with a native app wrapper and one-command installer), with standard browser-based compatibility on Windows and Linux.

## Features

### Insights
- **Library Overview:** Quick home-screen summary of your Spotify profile and playlists.
- **My Stats:** View your top 10, 25, 50, or 99 tracks and artists across 1 Month, 6 Months, and 1 Year, with artist/decade breakdowns and one-click playlist snapshots.

### Between Playlists
- **Sync Liked Songs:** Mirror your Liked Songs into a shareable playlist.
- **Copy Songs:** Copy unique tracks from one playlist into another without adding duplicates.
- **Remove Shared Songs:** Strip tracks from one playlist if they already exist in another.

### Single Playlist
- **Remove Duplicate Songs:** Detect and clean duplicate tracks inside any playlist.
- **Remove Unavailable Songs:** Clear out grayed-out or region-restricted tracks.

### Manage & Backup
- **Playlist Editor:** Edit names and descriptions, toggle visibility, or clean up empty playlists.
- **Export Playlists:** Back up playlists to CSV or JSON (automatically bundled into a ZIP for multiple playlists).
- **Import Playlist:** Restore from a CSV/JSON backup or paste a list of songs to match and import.

---

## Setup

**Prerequisites:** Python 3.10+, `git`, and a **Spotify Premium** account (required to create and use a Spotify Developer App with this tool).

### 1. Create a Spotify Developer App
1. Go to the [Spotify Developer Dashboard](https://developer.spotify.com/dashboard), log in with your Spotify account, and click **Create app**.
2. Fill in the app details:
   - **App name:**
     ```text
     Spotify Library Manager
     ```
   - **App description:**
     ```text
     Personal Streamlit app for managing Spotify playlists and viewing listening stats.
     ```
   - **Website:** Leave blank
   - **Redirect URI:**
     ```text
     http://127.0.0.1:8888/callback
     ```
3. Under **Which API/SDKs are you planning to use?**, select **Web API**.
4. Save the app, then copy your **Client ID** and **Client Secret**.


### 2. Clone the Repository
```bash
git clone https://github.com/koleton-murray/spotify-library-manager.git
cd spotify-library-manager
```
*(No manual `.env` setup needed—on first launch, the app will prompt you to paste your **Client ID** and **Client Secret** directly into the UI and save them locally to `.env`. You can still copy `.env.example` to `.env` manually if you prefer.)*

### 3. Run the App

#### Option A: Native macOS App (Recommended)
Run the one-time installer script:
```bash
chmod +x install_mac_app.sh
./install_mac_app.sh
```
This sets up `.venv`, installs dependencies, generates the app icon from `assets/icon.png`, and creates **`/Applications/Spotify Library Manager.app`** wrapped in a native macOS window (`pywebview`).

- Launch it from **Applications**, **Spotlight**, or drag it to your **Dock**.
- Quit cleanly anytime with `Cmd + Q` (this automatically stops the background Streamlit server).

> **Keep your local repo folder:** The installed `.app` is a lightweight wrapper that runs `run.sh` directly from this cloned folder (so code updates via `git pull` take effect automatically). Don't delete or move this folder—if you do relocate it, just re-run `./install_mac_app.sh` from the new path.

#### Option B: Run from Terminal (macOS / Linux / Windows)
On **macOS or Linux**, launch the native desktop window from your terminal (auto-bootstraps `.venv`):
```bash
./run.sh
```

On **Windows** (or to run manually in your browser on any OS):
```bash
python3 -m venv .venv
source .venv/bin/activate  # On Windows: .venv\Scripts\activate
pip install -r requirements.txt
streamlit run app.py
```

The first time you run the app, a browser window will open to authorize your Spotify account. Spotipy caches your token locally in `.cache`.

---

## Updating an Outdated Spotify Client Secret
If you rotate your Client Secret in the Spotify Developer Dashboard, the app will automatically detect the invalid credentials and show a **Spotify Authentication Required** screen:
1. Copy your new secret from the [Spotify Developer Dashboard](https://developer.spotify.com/dashboard) → **Settings**.
2. Paste your **Client ID** and new **Client Secret** into the in-app form and click **Save & Connect**.
3. The app automatically updates your local `.env`, clears the stale `.cache` token, and reconnects.

---

## API Rate Limits & Demo Mode
Spotify Development Mode apps enforce a rolling 24-hour API quota. This app caches your profile, playlists, and top-item data in `st.session_state` to minimize requests. If you ever hit a `429 QUOTA_EXCEEDED` error, the app automatically falls back to **Demo Mode** with sample data so you can still browse the UI, with a **Retry Live** button in the banner.

---

## Troubleshooting
- **Port `8501` already in use:** If a previous background server is stuck, kill it with:
  ```bash
  lsof -ti:8501 | xargs kill -9
  ```
- **macOS Dock icon didn't update:** If you re-run `./install_mac_app.sh` and macOS still shows an older icon, refresh the Dock cache with:
  ```bash
  killall Dock
  ```

---

## Uninstall
To remove the macOS app wrapper, unpin it from the Dock, and clear your local Spotify credentials and token cache, run this from the project folder:

```bash
rm -rf "/Applications/Spotify Library Manager.app" .env .cache
python3 -c '
import plistlib, subprocess
raw = subprocess.check_output(["defaults", "export", "com.apple.dock", "-"])
data = plistlib.loads(raw)
data["persistent-apps"] = [
    app for app in data.get("persistent-apps", [])
    if app.get("tile-data", {}).get("file-label") != "Spotify Library Manager"
]
subprocess.run(["defaults", "import", "com.apple.dock", "-"], input=plistlib.dumps(data), check=True)
' && killall Dock
```

To completely remove the project, delete the cloned `spotify-library-manager` folder afterward (this also removes `.venv`).

---

## Project Structure
```text
├── .streamlit/
│   └── config.toml          # Minimal toolbar config
├── assets/
│   └── icon.png             # App icon source (used for sidebar logo & macOS .icns)
├── core/
│   ├── auth.py              # Spotify OAuth, secret validation, & Demo Mode fallback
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
├── app.py                   # Streamlit entry point, navigation, & Library Overview
├── desktop.py               # Native macOS window wrapper (pywebview)
├── install_mac_app.sh       # One-command macOS .app bundle & icon installer
├── run.sh                   # Launcher script (bootstraps .venv & runs desktop.py)
├── .env.example
├── .gitignore
└── requirements.txt
```
