<p align="center">
  <img src="assets/icon.png" alt="Library Manager for Spotify Icon" width="120" />
</p>

# Library Manager for Spotify

A **macOS-first** desktop app for cleaning, organizing, backing up, and exploring your Spotify library via the Spotify Web API. Built with Streamlit and packaged as a native macOS app with a one-command installer; Windows and Linux are supported via a manual browser-based Python setup.

*This is an independent, open-source project built with the Spotify Web API. It is not affiliated with, endorsed by, or sponsored by Spotify.*

## Features

### Library Overview
- **Library Overview:** Home-screen summary of your Liked Songs, editable playlists, Public/Private split, and total playlist tracks, with an adjustable 1-, 2-, or 3-column playlist grid and a manual **↻ Refresh** button.

### Insights
- **My Stats:** Explore your top 10, 25, 50, or 99 tracks and artists across 1 Month, 6 Months, and 1 Year, with artist and decade breakdowns, fast local caching, and one-click playlist snapshots.

### Between Playlists
- **Sync Liked Songs:** Mirror your Liked Songs into a shareable playlist so friends can listen and follow along.
- **Copy Songs:** Copy unique tracks from one playlist into another—exact duplicates are skipped automatically, with an option to include similar versions.
- **Remove Shared Songs:** Strip tracks from one playlist if they already exist in another, leaving only the unique tracks behind.

### Single Playlist
- **Playlist Details:** Edit playlist names and descriptions, view each playlist's Public/Private status, or filter and bulk-delete empty and unwanted playlists.
- **Remove Songs:** Browse any playlist or Liked Songs newest-first with 24-hour local caching, search/filter, and batch-remove selected tracks.
- **Remove Duplicate Songs:** Detect exact duplicates and similar versions (remasters, singles, deluxe editions) inside any playlist or Liked Songs. Remembers recently scanned playlists so you can pick up where you left off, with options to rescan or mark playlists as reviewed.
- **Remove Unavailable Songs:** Scan any playlist or Liked Songs for grayed-out, delisted, or region-restricted tracks and clear them out cleanly.

### Backup
- **Export Playlists:** Back up one or more playlists to CSV or JSON (automatically bundled into a ZIP for multiple playlists), saving straight to your Downloads folder in the macOS app or downloading normally in your browser.
- **Import Playlists:** Restore a playlist from a CSV or JSON backup or paste a list of songs to match on Spotify—create and populate a new playlist in one click, or add only the missing songs to an existing playlist.

---

## Setup

**Prerequisites:** Python 3.10+, `git`, and a **Spotify Premium** account (required to create and use a Spotify Developer App with this tool).

### 1. Create a Spotify Developer App
1. Go to the [Spotify Developer Dashboard](https://developer.spotify.com/dashboard), log in with your Spotify account, and click **Create app**.
2. Fill in the app details:
   - **App name:**
     ```text
     Library Manager for Spotify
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
git clone https://github.com/koleton-murray/library-manager-for-spotify.git
cd library-manager-for-spotify
```
*(No manual `.env` setup needed—on first launch, the app will prompt you to paste your **Client ID** and **Client Secret** directly into the UI and save them locally to `.env`. You can still copy `.env.example` to `.env` manually if you prefer.)*

### 3. Run the App

#### Option A: Native macOS App (Recommended)
Run the one-time installer script:
```bash
chmod +x install_mac_app.sh
./install_mac_app.sh
```
This sets up `.venv`, installs dependencies, generates the app icon from `assets/icon.png`, and creates **`/Applications/Library Manager for Spotify.app`** wrapped in a native macOS window (`pywebview`).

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

## Local Caching, Rate Limits & Demo Mode
Spotify Development Mode apps enforce a strict rolling 24-hour API quota (counted from your API activity rather than resetting at midnight). To keep API usage minimal:
- **24-hour local disk cache (`.scan_cache.json`):** Library Overview, My Stats (per time range), and Duplicate/Unavailable scan results are cached locally across page switches and app restarts. Track counts, playlist renames, and deletions update the cache in place so you don't burn extra API calls, and you can manually sync anytime with **↻ Refresh** or **↻ Rescan**.
- **Demo Mode fallback:** If you hit a `429` rate limit (or skip login), the app offers **Demo Mode** with sample data, a live reset countdown banner, and a **Retry Connection** button.

### Spotify Web API Notes
- **Playlist visibility:** Spotify's Web API does not allow changing true Public/Private playlist visibility (only whether a playlist appears on your profile). The app displays visibility as read-only; change Public/Private status directly in Spotify.
- **2026 Web API updates:** Playlist deletions and saved-track removals use Spotify's `DELETE /me/library` endpoint (batched in groups of 40), and playlist creation on import uses `POST /me/playlists`.

---

## Updating or Clearing Spotify Credentials
- **Outdated Client Secret:** If you rotate your secret in the [Spotify Developer Dashboard](https://developer.spotify.com/dashboard) → **Settings**, the app detects invalid credentials and displays a **Spotify Authentication Required** form where you can paste the updated keys and click **Save & Connect**.
- **Reset anytime:** Use the **Clear Credentials** popover at the bottom of the sidebar to remove your local `.env`, `.cache`, `.rate_limit_reset`, and `.scan_cache.json` files and reconnect fresh.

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
To remove the macOS app wrapper, unpin it from the Dock, and clear your local Spotify credentials and caches, run this from the project folder:

```bash
rm -rf "/Applications/Library Manager for Spotify.app" .env .cache .scan_cache.json .rate_limit_reset
python3 -c '
import plistlib, subprocess
raw = subprocess.check_output(["defaults", "export", "com.apple.dock", "-"])
data = plistlib.loads(raw)
data["persistent-apps"] = [
    app for app in data.get("persistent-apps", [])
    if app.get("tile-data", {}).get("file-label") != "Library Manager for Spotify"
]
subprocess.run(["defaults", "import", "com.apple.dock", "-"], input=plistlib.dumps(data), check=True)
' && killall Dock
```

To completely remove the project, delete the cloned `library-manager-for-spotify` folder afterward (this also removes `.venv`).

---

## Project Structure
```text
├── .streamlit/
│   └── config.toml                 # Streamlit config
├── assets/
│   └── icon.png                    # App icon
├── core/
│   ├── auth.py                     # Spotify OAuth & Demo Mode
│   ├── library.py                  # Playlist writes & cache sync
│   ├── loading.py                  # Progress bars & toasts
│   ├── mock_spotify.py             # Demo Mode client
│   ├── playlist_grid.py            # Playlist card grid
│   ├── scan_cache.py               # 24h local cache
│   ├── scanner.py                  # Shared scan page flow
│   ├── tracks.py                   # Track fetching & matching
│   └── ui.py                       # Shared UI components
├── pages/
│   ├── my_stats.py                 # Listening stats
│   ├── sync_liked_songs.py         # Liked Songs mirror
│   ├── copy_songs.py               # Copy unique tracks
│   ├── remove_shared_songs.py      # Remove overlapping tracks
│   ├── remove_songs.py             # Browse & batch-remove tracks
│   ├── remove_duplicate_songs.py   # Duplicate track cleaner
│   ├── remove_unavailable_songs.py # Unavailable track cleaner
│   ├── manage_playlists.py         # Edit & delete playlists
│   ├── export_playlists.py         # CSV/JSON/ZIP export
│   └── import_playlists.py         # Backup & list import
├── tests/
│   └── test_smoke.py               # Unit & Demo Mode smoke tests
├── app.py                          # Entry point & Library Overview
├── desktop.py                      # macOS window wrapper
├── install_mac_app.sh              # macOS .app installer
├── run.sh                          # Launcher script
├── .env.example
├── .gitignore
└── requirements.txt
```
