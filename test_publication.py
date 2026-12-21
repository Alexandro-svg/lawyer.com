import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from pyquery import PyQuery as pq

import collect_urls
from import_lawyers import row_to_lawyer
from merge_and_check import merge_urls
from scrape_test import build_locations
from url_state import load_url_state, save_json_atomically, save_url_state


class FakeResponse:
    def __init__(self, text: str, status_code: int = 200):
        self.text = text
        self.status_code = status_code

    def raise_for_status(self):
        if self.status_code >= 400:
            raise RuntimeError(f"HTTP {self.status_code}")


class UrlStateTests(unittest.TestCase):
    def test_old_state_and_merge_preserve_progress(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "urls.json"
            path.write_text(json.dumps({"lawyers": {"old": {"url": "https://www.lawyer.com/old.html"}}}), encoding="utf-8")
            state = load_url_state(path)
            self.assertEqual(state["processed_locations"], [])
            state["processed_locations"].append("https://example.test/city")
            merge_urls(state, {"https://www.lawyer.com/old.html", "https://www.lawyer.com/new.html"})
            save_url_state(path, state)
            reloaded = load_url_state(path)
            self.assertEqual(set(reloaded["lawyers"]), {"old", "new"})
            self.assertEqual(reloaded["processed_locations"], ["https://example.test/city"])

    def test_success_and_repeat_do_not_duplicate(self):
        page = '<div id="listing-box"><div class="cardwrap"><div class="name-title"><a href="/sample-1.html">Sample</a></div></div></div>'
        state = {"lawyers": {}}
        with patch.object(collect_urls, "fetch_with_retry", return_value=(FakeResponse(page), object())):
            with patch.object(collect_urls.time, "sleep"):
                first, _ = collect_urls.scrape_location(object(), "https://www.lawyer.com/city.htm", "City", state)
                second, _ = collect_urls.scrape_location(object(), "https://www.lawyer.com/city.htm", "City", state)
        self.assertEqual((first, second, len(state["lawyers"])), (1, 0, 1))

    def test_failed_atomic_write_keeps_existing_file(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "state.json"
            path.write_text('{"preserved": true}', encoding="utf-8")
            with self.assertRaises(TypeError):
                save_json_atomically(path, {"not_json": {"a_set"}})
            self.assertEqual(json.loads(path.read_text(encoding="utf-8")), {"preserved": True})

    def test_failure_on_second_page_raises(self):
        first = '<div id="listing-box"><div class="cardwrap"><div class="name-title"><a href="/sample-1.html">Sample</a></div></div></div><div class="sponsor-heading"><span class="next-arrow"><a href="/page2.htm">next</a></span></div>'
        responses = iter([(FakeResponse(first), object()), (FakeResponse("<html>Access denied</html>"), object())])
        state = {"lawyers": {}}
        with patch.object(collect_urls, "fetch_with_retry", side_effect=lambda *_: next(responses)):
            with patch.object(collect_urls.time, "sleep"):
                with self.assertRaises(Exception):
                    collect_urls.scrape_location(object(), "https://www.lawyer.com/city.htm", "City", state)
        self.assertNotIn("https://www.lawyer.com/city.htm", state.get("processed_locations", []))

    def test_block_or_invalid_locations_do_not_replace_file(self):
        with self.assertRaises(Exception):
            build_locations("<html>captcha</html>")
        result = build_locations(
            '<div id="tab-city"><div class="alphabetical-city-container"><ul class="row"><li><a href="/a.htm">A</a></li></ul></div></div>'
            '<div id="tab-county"><div class="alphabetical-city-container"><ul class="row"><li><a href="/c.htm">C</a></li></ul></div></div>'
        )
        self.assertEqual((result["cities_count"], result["counties_count"]), (1, 1))

    def test_firm_url_supports_new_and_old_keys(self):
        base = {
            "address": "1 Test St, Testville, CA 99999", "lawyer_id": "1", "is_premium": 0,
            "latitude": None, "longitude": None, "fee_info": None, "office_hours_json": "[]",
            "experience_history_json": "[]", "verified_highlights_json": "[]", "slug": "sample",
            "profile_url": "https://example.test/sample.html", "name": "Sample Lawyer", "firm_name": "Sample Firm",
            "membership_status": "Free", "found_in_locations_json": "[]", "phone": None,
            "practice_areas_json": "[]", "admissions_json": "[]", "education_json": "[]", "languages_json": "[]",
            "recognitions_json": "[]", "about": "", "photo_url": "", "experience_years": None,
        }
        for key in ("firm_url", "url"):
            row = dict(base, firm_profile_json=json.dumps({key: "https://example.test/firm"}))
            self.assertEqual(row_to_lawyer(row).firm_url, "https://example.test/firm")


if __name__ == "__main__":
    unittest.main()
