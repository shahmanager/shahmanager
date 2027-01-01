import io
import json
import os
import sys
import tempfile
import unittest
import urllib.error
import xml.etree.ElementTree as ET
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
import build_readme_assets as gen

SAMPLE_SNAPSHOT = {
    "login": "shahmanager",
    "generated_at": "2027-01-01T00:00:00Z",
    "contributions": 4321,
    "contribution_days": [{"date": f"2026-12-{d:02d}", "count": c} for d, c in zip(range(1, 11), [0, 1, 1, 1, 0, 1, 0, 1, 1, 0])],
    "longest_streak": 3,
    "current_streak": 0,
    "source_repos": 19,
    "stars": 7,
    "followers": 3,
}


class StreakTests(unittest.TestCase):
    def test_all_runs_and_trailing_zero(self):
        days = [{"date": f"2026-01-{i:02d}", "count": c} for i, c in enumerate([0, 1, 1, 1, 0, 1, 0], 1)]
        self.assertEqual(gen.compute_streaks(days), {"longest": 3, "current": 0})

    def test_active_today_counts_current(self):
        days = [{"date": "2026-01-01", "count": 0}, {"date": "2026-01-02", "count": 1}, {"date": "2026-01-03", "count": 2}]
        self.assertEqual(gen.compute_streaks(days), {"longest": 2, "current": 2})

    def test_empty_and_all_zero(self):
        self.assertEqual(gen.compute_streaks([]), {"longest": 0, "current": 0})
        self.assertEqual(gen.compute_streaks([{"date": "2026-01-01", "count": 0}]), {"longest": 0, "current": 0})


class SvgTests(unittest.TestCase):
    def test_all_svgs_are_accessible_well_formed_and_reduced_motion_safe(self):
        for name, svg in gen.build_files(SAMPLE_SNAPSHOT).items():
            with self.subTest(name=name):
                root = ET.fromstring(svg)
                self.assertTrue(root.tag.endswith("svg"))
                self.assertEqual(root.attrib.get("role"), "img")
                self.assertIsNotNone(root.find("{http://www.w3.org/2000/svg}title"))
                self.assertIsNotNone(root.find("{http://www.w3.org/2000/svg}desc"))
                self.assertIn("prefers-reduced-motion: reduce", svg)
                self.assertNotIn("http://", svg.replace("http://www.w3.org/2000/svg", ""))
                self.assertNotIn("https://", svg)
                self.assertNotIn("<script", svg)
                self.assertNotIn("foreignObject", svg)
                self.assertNotIn("href=", svg)

    def test_stats_use_snapshot_values(self):
        svg = gen.build_files(SAMPLE_SNAPSHOT)["stats.svg"]
        for value in ("4321", "19", "7", "3"):
            self.assertIn(value, svg)
        self.assertIn("contributions", svg)
        self.assertIn("source repositories", svg)
        self.assertIn("stars", svg)
        self.assertIn("longest streak", svg)

    def test_hero_uses_approved_headline(self):
        svg = gen.build_files(SAMPLE_SNAPSHOT)["hero.svg"]
        self.assertIn("Arya Shah", svg)
        self.assertIn("Computer Engineer, NMIMS 2027.", svg)
        self.assertIn("Curious by instinct, builder by choice.", svg)

    def test_build_files_is_deterministic(self):
        first = gen.build_files(SAMPLE_SNAPSHOT)
        second = gen.build_files(SAMPLE_SNAPSHOT)
        self.assertEqual(first, second)

    def test_check_assets_reports_missing_and_drifted_files(self):
        files = {"hero.svg": "<svg/>", "stats.svg": "<svg/>"}
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp)
            gen.write_assets(files, target)
            self.assertEqual(gen.check_assets(files, target), [])
            (target / "hero.svg").write_text("changed", encoding="utf-8")
            self.assertEqual(gen.check_assets(files, target), ["hero.svg"])
            (target / "stats.svg").unlink()
            self.assertEqual(sorted(gen.check_assets(files, target)), ["hero.svg", "stats.svg"])


class CardTests(unittest.TestCase):
    def test_build_files_contains_hero_stats_and_six_cards(self):
        files = gen.build_files(SAMPLE_SNAPSHOT)
        self.assertEqual(len(files), 8)
        self.assertEqual(
            {name for name in files if name.startswith("card-")},
            {
                "card-onto-ci.svg",
                "card-querygate.svg",
                "card-queryscope.svg",
                "card-carddesk.svg",
                "card-founders-office-radar.svg",
                "card-gtm-pipeline-kit.svg",
            },
        )

    def test_cards_contain_exact_proof_strings_and_links(self):
        files = gen.build_files(SAMPLE_SNAPSHOT)
        expected = {
            "card-onto-ci.svg": ["21/30", "24/30", "27/30", "15", "SAMPLE"],
            "card-querygate.svg": ["76/76", "0 false allows", "0 false denies", "61 tests"],
            "card-queryscope.svg": ["100%", "18 held out", "13/13", "9,994", "5/6"],
            "card-carddesk.svg": ["500+", "2 live exhibitions", "August 2026"],
            "card-founders-office-radar.svg": ["Composio", "12/18", "Atlys", "13/26", "Prodigal", "4/9", "2026-12-28"],
            "card-gtm-pipeline-kit.svg": ["30 real accounts", "0 network calls", "10 reused drafts", "20 labelled templates"],
        }
        for name, needles in expected.items():
            for needle in needles:
                self.assertIn(needle, files[name], msg=f"{name} missing {needle}")

    def test_no_forbidden_copy_in_any_asset(self):
        for name, svg in gen.build_files(SAMPLE_SNAPSHOT).items():
            with self.subTest(name=name):
                self.assertNotIn("\u2014", svg)
                self.assertNotIn("\u2013", svg)
                self.assertNotIn("p95", svg.lower())
                self.assertNotIn("Open to", svg)
                self.assertNotIn("4.7 ms", svg)

    def test_every_card_declares_a_link_metadata(self):
        for project in gen.PROJECTS:
            svg = gen.render_card(project)
            self.assertIn(f'data-link="{project["link"]}"', svg)


class FetchSafetyTests(unittest.TestCase):
    """A failed fetch must raise and must never touch the snapshot file."""

    def _existing_snapshot(self, root: Path) -> Path:
        data_dir = root / "data"
        data_dir.mkdir(parents=True, exist_ok=True)
        path = data_dir / "profile.json"
        path.write_text(
            json.dumps(SAMPLE_SNAPSHOT, sort_keys=True, indent=2) + "\n",
            encoding="utf-8",
            newline="\n",
        )
        return path

    def test_fetch_snapshot_raises_when_urlopen_raises(self):
        with mock.patch.object(
            gen.urllib.request, "urlopen", side_effect=OSError("network down")
        ):
            with self.assertRaises(RuntimeError):
                gen.fetch_snapshot("shahmanager", "secret-token")

    def test_fetch_snapshot_raises_on_http_error_and_keeps_body(self):
        error = urllib.error.HTTPError(
            gen.GRAPHQL_URL,
            502,
            "Bad Gateway",
            {},
            io.BytesIO(b"upstream failure body"),
        )
        with mock.patch.object(gen.urllib.request, "urlopen", side_effect=error):
            with self.assertRaises(RuntimeError) as ctx:
                gen.fetch_snapshot("shahmanager", "secret-token")
        self.assertIn("upstream failure body", str(ctx.exception))

    def test_fetch_snapshot_raises_on_graphql_errors(self):
        class FakeResponse:
            def __init__(self, payload):
                self._payload = payload

            def read(self):
                return json.dumps(self._payload).encode("utf-8")

            def __enter__(self):
                return self

            def __exit__(self, exc_type, exc, tb):
                return False

        payload = {"errors": [{"message": "graphql boom"}]}
        with mock.patch.object(
            gen.urllib.request, "urlopen", return_value=FakeResponse(payload)
        ):
            with self.assertRaises(RuntimeError) as ctx:
                gen.fetch_snapshot("shahmanager", "secret-token")
        self.assertIn("graphql boom", str(ctx.exception))

    def test_fetch_snapshot_success_maps_payload(self):
        payload = {
            "data": {
                "user": {
                    "followers": {"totalCount": 2},
                    "repositories": {
                        # ownerAffiliations: OWNER payload: 19 owned non-fork
                        # repositories, with a single star across them.
                        "totalCount": 19,
                        "nodes": [{"stargazerCount": 1}]
                        + [{"stargazerCount": 0} for _ in range(18)],
                    },
                    "contributionsCollection": {
                        "contributionCalendar": {
                            "totalContributions": 4,
                            "weeks": [
                                {
                                    "contributionDays": [
                                        {"date": "2026-12-30", "contributionCount": 0},
                                        {"date": "2026-12-31", "contributionCount": 2},
                                        {"date": "2027-01-01", "contributionCount": 1},
                                    ]
                                }
                            ],
                        }
                    },
                }
            }
        }

        class FakeResponse:
            def read(self):
                return json.dumps(payload).encode("utf-8")

            def __enter__(self):
                return self

            def __exit__(self, exc_type, exc, tb):
                return False

        with mock.patch.object(
            gen.urllib.request, "urlopen", return_value=FakeResponse()
        ) as urlopen_mock:
            snapshot = gen.fetch_snapshot("shahmanager", "secret-token")

        request = urlopen_mock.call_args[0][0]
        request_body = json.loads(request.data.decode("utf-8"))
        sent_query = request_body["query"]
        self.assertIn("ownerAffiliations: OWNER", sent_query)
        self.assertIn("isFork: false", sent_query)
        self.assertIn("privacy: PUBLIC", sent_query)
        self.assertEqual(
            request.get_header("Authorization"), "Bearer secret-token"
        )

        self.assertEqual(snapshot["login"], "shahmanager")
        self.assertEqual(snapshot["contributions"], 4)
        self.assertEqual(
            snapshot["contribution_days"],
            [
                {"date": "2026-12-30", "count": 0},
                {"date": "2026-12-31", "count": 2},
                {"date": "2027-01-01", "count": 1},
            ],
        )
        self.assertEqual(snapshot["longest_streak"], 2)
        self.assertEqual(snapshot["current_streak"], 2)
        self.assertEqual(snapshot["source_repos"], 19)
        self.assertEqual(snapshot["stars"], 1)
        self.assertEqual(snapshot["followers"], 2)
        self.assertTrue(snapshot["generated_at"].endswith("Z"))

    def test_main_fetch_failure_leaves_existing_snapshot_unchanged(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            snapshot_path = self._existing_snapshot(root)
            assets_dir = root / "assets"
            original_bytes = snapshot_path.read_bytes()
            env = dict(os.environ)
            env["GITHUB_TOKEN"] = "bad-token"
            env.pop("GH_TOKEN", None)
            with mock.patch.object(gen, "DATA_PATH", snapshot_path), \
                 mock.patch.object(gen, "ASSETS_DIR", assets_dir), \
                 mock.patch.object(
                     gen, "fetch_snapshot", side_effect=RuntimeError("fetch failed")
                 ), \
                 mock.patch.dict(os.environ, env, clear=True):
                rc = gen.main(["--fetch"])
            self.assertEqual(rc, 1)
            self.assertEqual(snapshot_path.read_bytes(), original_bytes)
            self.assertFalse(assets_dir.exists())
            self.assertNotIn(b"bad-token", snapshot_path.read_bytes())


class ReadmeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.readme = (gen.ROOT / "README.md").read_text(encoding="utf-8")

    def test_readme_embeds_all_generated_assets(self):
        expected = ["assets/hero.svg", "assets/stats.svg"] + [
            f"assets/card-{p['slug']}.svg" for p in gen.PROJECTS
        ]
        for ref in expected:
            self.assertIn(ref, self.readme)
            self.assertTrue((gen.ROOT / ref).is_file(), msg=f"missing {ref}")

    def test_readme_keeps_approved_headline_and_contact(self):
        self.assertIn("Arya Shah", self.readme)
        self.assertIn("Computer Engineer, NMIMS 2027. Curious by instinct, builder by choice.", self.readme)
        self.assertIn("https://aryashah.pages.dev", self.readme)

    def test_readme_removed_forbidden_copy(self):
        for bad in ("Open to", "p95", "4.7 ms", "\u2014", "\u2013", "Available immediately"):
            self.assertNotIn(bad, self.readme, msg=f"found forbidden copy: {bad}")

    def test_readme_links_six_cards(self):
        for project in gen.PROJECTS:
            self.assertIn(project["link"], self.readme)

    def test_readme_has_required_sections(self):
        for heading in ("## Selected work", "## More work", "## Open source", "## Stack", "## Notes"):
            self.assertIn(heading, self.readme)


class WorkflowTests(unittest.TestCase):
    def test_workflow_refreshes_assets_weekly_with_write_permission(self):
        path = gen.ROOT / ".github" / "workflows" / "readme-assets.yml"
        self.assertTrue(path.is_file())
        text = path.read_text(encoding="utf-8")
        for needle in ("schedule:", "workflow_dispatch:", "contents: write", "build_readme_assets.py --fetch", "secrets.GITHUB_TOKEN", "unittest", "git push"):
            self.assertIn(needle, text)


if __name__ == "__main__":
    unittest.main()
