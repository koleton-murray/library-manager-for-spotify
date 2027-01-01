import unittest
from pathlib import Path
from unittest.mock import patch

import streamlit as st
from streamlit.testing.v1 import AppTest

from core import scan_cache
from core.library import build_playlist_options, create_playlist, update_playlist_count
from core.mock_spotify import MockSpotifyClient
from core.tracks import compare_tracks, fetch_liked_tracks_page
from core.ui import format_visibility, pluralize
from desktop import find_available_port

PAGES = [
    "pages/my_stats.py",
    "pages/sync_liked_songs.py",
    "pages/copy_songs.py",
    "pages/remove_shared_songs.py",
    "pages/remove_songs.py",
    "pages/remove_duplicate_songs.py",
    "pages/remove_unavailable_songs.py",
    "pages/manage_playlists.py",
    "pages/export_playlists.py",
    "pages/import_playlists.py",
]


class CoreHelpersTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp_cache = Path("/tmp/slm_test_scan_cache.json")
        if self._tmp_cache.exists():
            self._tmp_cache.unlink()
        self._patcher = patch.object(scan_cache, "SCAN_CACHE_PATH", self._tmp_cache)
        self._patcher.start()
        scan_cache.clear_scan_cache_file()

    def tearDown(self) -> None:
        scan_cache.clear_scan_cache_file()
        self._patcher.stop()

    def test_compare_tracks(self) -> None:
        src = [
            {"uri": "spotify:track:1", "isrc": "A", "name": "Song A", "norm_key": ("songa", "art")},
            {"uri": "spotify:track:1", "isrc": "A", "name": "Song A", "norm_key": ("songa", "art")},
            {"uri": "spotify:track:2", "isrc": "B", "name": "Song B (Remaster)", "norm_key": ("songb", "art")},
            {"uri": "spotify:track:3", "isrc": "C", "name": "Song C", "norm_key": ("songc", "art")},
        ]
        tgt = [
            {"uri": "spotify:track:1", "isrc": "A", "name": "Song A", "norm_key": ("songa", "art")},
            {"uri": "spotify:track:9", "isrc": "Z", "name": "Song B", "norm_key": ("songb", "art")},
        ]
        diff = compare_tracks(src, tgt, dedupe_source=True)
        self.assertEqual(len(diff["exact"]), 2)
        self.assertEqual(len(diff["similar"]), 1)
        self.assertEqual(diff["similar"][0]["matched_name"], "Song B")
        self.assertEqual(len(diff["unique"]), 1)

    def test_build_playlist_options_disambiguates_duplicates(self) -> None:
        opts = build_playlist_options([
            {"id": "a", "name": "Chill", "tracks": {"total": 10}},
            {"id": "b", "name": "Chill", "tracks": {"total": 10}},
        ])
        self.assertEqual(list(opts.keys()), ["Chill (10 tracks)", "Chill (10 tracks) #2"])

    def test_update_playlist_count_no_double_counting(self) -> None:
        shared_pl = {"id": "pl_1", "name": "Mix", "tracks": {"total": 0}}
        returned_pl = {"id": "pl_1", "name": "Mix", "tracks": {"total": 0}}
        st.session_state["playlists"] = [shared_pl]
        st.session_state["library_overview"] = {"playlists": [shared_pl], "liked_total": 5, "scanned_at": 0}
        update_playlist_count(returned_pl, delta=20)
        self.assertEqual(shared_pl["tracks"]["total"], 20)
        self.assertEqual(returned_pl["tracks"]["total"], 20)

    def test_create_playlist_updates_cache_in_place(self) -> None:
        sp = MockSpotifyClient()
        st.session_state["playlists"] = list(sp._playlists)
        st.session_state["library_overview"] = {
            "playlists": list(sp._playlists),
            "liked_total": 142,
            "scanned_at": 0,
        }
        created = create_playlist(sp, "AAA Fresh Playlist", description="Test")
        self.assertEqual(st.session_state["playlists"][0]["id"], created["id"])

    def test_track_list_cache_and_liked_page_fetch(self) -> None:
        sp = MockSpotifyClient()
        page1, total = fetch_liked_tracks_page(sp, offset=0, limit=5)
        self.assertEqual(len(page1), 5)
        self.assertEqual(total, len(sp._tracks))
        self.assertTrue(page1[0]["added_at"])

        scan_cache.save_cached_tracks("pl_test", page1, total=total, complete=False)
        cached = scan_cache.get_cached_tracks("pl_test")
        self.assertIsNotNone(cached)
        self.assertEqual(len(cached["tracks"]), 5)
        self.assertFalse(cached["complete"])

        scan_cache.invalidate_playlist_scans("pl_test")
        self.assertIsNone(scan_cache.get_cached_tracks("pl_test"))

    def test_ui_and_desktop_helpers(self) -> None:
        self.assertEqual(pluralize(1, "track"), "1 track")
        self.assertEqual(pluralize(1200, "track"), "1,200 tracks")
        self.assertEqual(format_visibility({"public": True}), "🌐 Public")
        self.assertEqual(format_visibility({"collaborative": True}), "🤝 Collaborative")
        self.assertEqual(format_visibility({"public": False}), "🔒 Private")
        self.assertIsInstance(find_available_port(), int)


REPO_ROOT = Path(__file__).resolve().parent.parent


class PageSmokeTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp_cache = Path("/tmp/slm_test_smoke_cache.json")
        if self._tmp_cache.exists():
            self._tmp_cache.unlink()
        self._patcher = patch.object(scan_cache, "SCAN_CACHE_PATH", self._tmp_cache)
        self._patcher.start()
        scan_cache.clear_scan_cache_file()

    def tearDown(self) -> None:
        scan_cache.clear_scan_cache_file()
        self._patcher.stop()

    def test_all_pages_render_in_demo_mode(self) -> None:
        for page in PAGES:
            with self.subTest(page=page):
                at = AppTest.from_file(str(REPO_ROOT / page))
                at.session_state["demo_mode"] = True
                at.run()
                self.assertFalse(at.exception, f"{page}: {at.exception}")


if __name__ == "__main__":
    unittest.main()
