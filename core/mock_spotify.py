class MockSpotifyClient:
    """Drop-in replacement for spotipy.Spotify when the live API is rate-limited."""

    def __init__(self):
        self._user = {
            "id": "demo_user",
            "display_name": "Demo User (Offline)",
            "images": [],
            "external_urls": {"spotify": "https://open.spotify.com"},
        }
        self._tracks = [
            {
                "id": f"mock_track_{i}",
                "uri": f"spotify:track:mock_track_{i}",
                "name": title,
                "duration_ms": dur_ms,
                "artists": [
                    {
                        "id": f"mock_artist_{artist}",
                        "name": artist,
                        "external_urls": {"spotify": "https://open.spotify.com"},
                    }
                ],
                "album": {
                    "id": f"mock_album_{i}",
                    "name": album,
                    "release_date": year,
                    "images": [],
                },
                "external_urls": {"spotify": "https://open.spotify.com"},
            }
            for i, (title, artist, album, year, dur_ms) in enumerate([
                ("Midnight Run", "The Neon Pines", "Afterglow", "2024", 214000),
                ("Glass Horizon", "Clara Vance", "Daybreak", "2025", 198000),
                ("Static Dreams", "The Neon Pines", "Afterglow", "2024", 242000),
                ("Velvet Sky", "Milo Park", "Coastline", "2019", 185000),
                ("Paper Lanterns", "Sora & The Waves", "Drift", "2022", 231000),
                ("Golden Hour", "Clara Vance", "Daybreak", "2025", 204000),
                ("Echoes of 1998", "Atlas Grey", "Retrograde", "2016", 267000),
                ("City Lights", "Milo Park", "Coastline", "2019", 192000),
                ("Chasing Rain", "The Neon Pines", "Nightfall", "2021", 225000),
                ("Starlight Drive", "Luna Reef", "Open Road", "2008", 251000),
                ("Signal Lost", "Atlas Grey", "Retrograde", "2016", 209000),
                ("Sunday Morning", "Sora & The Waves", "Drift", "2022", 178000),
            ], 1)
        ]
        self._artists = [
            {
                "id": f"mock_artist_{name}",
                "name": name,
                "images": [],
                "genres": [],
                "external_urls": {"spotify": "https://open.spotify.com"},
            }
            for name in [
                "The Neon Pines",
                "Clara Vance",
                "Milo Park",
                "Atlas Grey",
                "Sora & The Waves",
                "Luna Reef",
            ]
        ]
        self._playlists = [
            {
                "id": f"mock_pl_{i}",
                "name": name,
                "description": desc,
                "public": public,
                "collaborative": collab,
                "owner": {"id": "demo_user", "display_name": "Demo User (Offline)"},
                "images": [],
                "tracks": {"total": count},
                "external_urls": {"spotify": "https://open.spotify.com"},
            }
            for i, (name, desc, public, collab, count) in enumerate([
                ("Running Mix", "High-tempo tracks for morning runs", True, False, 42),
                ("Chill Coding", "Lo-fi and instrumentals", False, False, 68),
                ("Road Trip 2026", "Shared favorites", True, True, 35),
                ("Liked Songs Mirror", "Synced from Liked Songs", True, False, 142),
            ], 1)
        ]

    # --- Read Endpoints ---
    def current_user(self):
        return self._user

    def current_user_playlists(self, limit=50, offset=0):
        return {"items": self._playlists[offset:offset + limit], "total": len(self._playlists), "next": None}

    def current_user_saved_tracks(self, limit=20, offset=0, **kwargs):
        items = [
            {"track": t, "added_at": f"2026-12-{max(1, 30 - (offset + i)):02d}T18:00:00Z"}
            for i, t in enumerate(self._tracks[offset:offset + limit])
        ]
        return {"items": items, "total": len(self._tracks), "next": None}

    def current_user_saved_tracks_delete(self, tracks=None):
        return None

    def current_user_top_tracks(self, limit=20, offset=0, time_range="medium_term"):
        return {"items": self._tracks[offset:offset + limit], "total": len(self._tracks), "next": None}

    def current_user_top_artists(self, limit=20, offset=0, time_range="medium_term"):
        return {"items": self._artists[offset:offset + limit], "total": len(self._artists), "next": None}

    def playlist_items(self, playlist_id, limit=100, offset=0, **kwargs):
        items = [
            {"track": t, "added_at": f"2026-12-{min(28, offset + i + 1):02d}T12:00:00Z"}
            for i, t in enumerate(self._tracks[offset:offset + limit])
        ]
        return {"items": items, "total": len(self._tracks), "next": None}

    def next(self, result):
        return None

    # --- Write Endpoints (No-ops in Demo Mode) ---
    def current_user_playlist_create(self, name, public=True, collaborative=False, description=""):
        new_pl = {
            "id": f"mock_pl_{len(self._playlists) + 1}",
            "name": name,
            "description": description,
            "public": public,
            "collaborative": collaborative,
            "owner": {"id": "demo_user", "display_name": "Demo User (Offline)"},
            "images": [],
            "tracks": {"total": 0},
            "external_urls": {"spotify": "https://open.spotify.com"},
        }
        self._playlists.insert(0, new_pl)
        return new_pl

    def user_playlist_create(self, user, name, public=True, collaborative=False, description=""):
        return self.current_user_playlist_create(
            name=name,
            public=public,
            collaborative=collaborative,
            description=description,
        )

    def search(self, q, limit=10, offset=0, type="track", market=None):
        query = (q or "").lower()
        matches = [
            t for t in self._tracks
            if query in t["name"].lower()
            or any(query in a["name"].lower() for a in t.get("artists", []))
        ]
        items = (matches or self._tracks)[offset : offset + limit]
        return {"tracks": {"items": items, "total": len(items)}}

    def playlist_add_items(self, playlist_id, items, position=None):
        return {"snapshot_id": "mock_snapshot"}

    def playlist_replace_items(self, playlist_id, items):
        for pl in self._playlists:
            if pl["id"] == playlist_id:
                pl["tracks"]["total"] = len(items)
                break
        return {"snapshot_id": "mock_snapshot"}

    def playlist_remove_all_occurrences_of_items(self, playlist_id, items, snapshot_id=None):
        return {"snapshot_id": "mock_snapshot"}

    def playlist_change_details(self, playlist_id, **kwargs):
        return None

    def current_user_unfollow_playlist(self, playlist_id):
        self._playlists = [p for p in self._playlists if p["id"] != playlist_id]
        return None
