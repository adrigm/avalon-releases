"""The choices of emulator_catalog.py, the same as Avalon's own (EmulatorSourcesTest). python3 -m unittest discover tools"""

import datetime
import io
import json
import os
import sys
import unittest
import urllib.error
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import emulator_catalog  # noqa: E402
from emulator_catalog import (  # noqa: E402
    commit_message, dated_version, dolphin_latest, entry_for, index_versions, newest, pick, ppsspp_latest, shape, to_tell, with_first_run)

ARM64 = ["arm64-v8a", "armeabi-v7a", "armeabi"]


class PickTest(unittest.TestCase):

    def test_the_only_one_or_the_one_preferred(self):
        self.assertEqual(0, pick(["flycast-2.7.apk"], None, ARM64))
        self.assertEqual(1, pick(["azahar-android-googleplay-2126.2.apk", "azahar-android-vanilla-2126.2.apk"], "vanilla", ARM64))
        self.assertEqual(0, pick(["azaharplus-2127.1-A-android_coexists_with_azahar.apk",
                                  "azaharplus-2127.1-A-android_replaces_azahar.apk"], "coexists", ARM64))
        self.assertIsNone(pick(["app-a13-sdk33.apk", "app-a15-sdk35.apk"], None, ARM64))
        self.assertEqual(0, pick(["emulator.apk"], "standard", ARM64))
        self.assertIsNone(pick([], None, ARM64))

    def test_the_apps_for_other_processors_are_set_aside(self):
        names = ["emu-x86_64.apk", "emu-arm64-v8a.apk", "emu-armeabi-v7a.apk"]
        self.assertEqual(1, pick(names, None, ["arm64-v8a"]))
        self.assertEqual(0, pick(names, None, ["x86_64", "x86"]))
        self.assertEqual(1, pick(names, None, ARM64))
        self.assertIsNone(pick(["emu-universal.apk", "emu-arm64-v8a.apk"], None, ARM64))
        self.assertEqual(0, pick(["emu-release.apk", "emu-debug.apk"], None, ARM64))

    def test_another_app_beside_it_is_never_the_one(self):
        self.assertEqual(1, pick(["EmuCoreV-0.3.3-parallel-v033.apk", "EmuCoreV.v0.3.3.apk"], None, ARM64, "parallel"))
        self.assertIsNone(pick(["EmuCoreV-0.3.3-parallel-v033.apk"], None, ARM64, "parallel"))


class NewestTest(unittest.TestCase):
    SOURCE = {"downloads": "https://github.com/a/b/releases/download/"}

    def asset(self, name, digest=None, size=10):
        return {"name": name, "browser_download_url": self.SOURCE["downloads"] + name, "size": size,
                "digest": "sha256:" + digest if digest else None}

    def test_previews_and_drafts_wait_and_earlier_files_are_known(self):
        a, b, c = "a" * 64, "b" * 64, "c" * 64
        entries = [
            {"tag_name": "v3.0-rc1", "prerelease": True, "assets": [self.asset("emu-3.0rc.apk", c)]},
            {"tag_name": "v2.1", "draft": True, "assets": [self.asset("emu-2.1.apk", c)]},
            {"tag_name": "v2.0", "published_at": "2026-12-01T00:00:00Z",
             "assets": [self.asset("emu-2.0.apk", a), self.asset("emu-2.0-copy.apk", a)]},
            {"tag_name": "v1.9", "prerelease": True, "assets": [self.asset("emu-1.9.apk", b)]},
        ]
        state, release, earlier = newest(entries, self.SOURCE, ARM64)
        self.assertEqual("found", state)
        self.assertEqual("2.0", release["version"])
        self.assertEqual(a, release["published_sha256"])
        self.assertEqual([b], earlier)

    def test_a_version_with_no_app_is_passed_over(self):
        # Azahar RF publishes a driver for its GPU as a version of its own, with a zip and no app.
        entries = [
            {"tag_name": "turnip-v51", "assets": [self.asset("Turnip_Azahar_v51.zip")]},
            {"tag_name": "9399f2793", "assets": [self.asset("azahar-rf-9399f2793.apk", "d" * 64)]},
        ]
        state, release, _ = newest(entries, self.SOURCE, ARM64)
        self.assertEqual("found", state)
        self.assertEqual("9399f2793", release["version"])

    def test_the_last_one_published_whatever_place_it_has_in_the_list(self):
        # XenDroid: GitHub lists its last version under the one published five hours before it.
        a, b, c = "a" * 64, "b" * 64, "c" * 64
        entries = [
            {"tag_name": "XenDroid-c4f6863", "published_at": "2026-08-14T11:11:00Z", "assets": [self.asset("x-c4f6863.apk", a)]},
            {"tag_name": "XenDroid-0b11201", "published_at": "2026-08-14T12:30:00-04:00", "assets": [self.asset("x-0b11201.apk", b)]},
            {"tag_name": "XenDroid-1f6734c", "published_at": "2026-08-10T09:00:00Z", "assets": [self.asset("x-1f6734c.apk", c)]},
        ]
        state, release, earlier = newest(entries, self.SOURCE, ARM64)
        self.assertEqual("found", state)
        self.assertEqual("XenDroid-0b11201", release["version"])
        self.assertEqual([a, c], earlier)
        # Where one does not say when, as they are listed.
        entries[2]["published_at"] = None
        self.assertEqual("XenDroid-c4f6863", newest(entries, self.SOURCE, ARM64)[1]["version"])

    def test_files_from_elsewhere_do_not_count(self):
        entries = [{"tag_name": "1", "assets": [{"name": "x.apk", "browser_download_url": "https://elsewhere/x.apk", "size": 3}]}]
        self.assertEqual("none", newest(entries, self.SOURCE, ARM64)[0])

    def test_two_apps_and_nothing_to_tell_them_apart(self):
        entries = [{"tag_name": "1", "assets": [self.asset("a13.apk"), self.asset("a15.apk")]}]
        self.assertEqual("unclear", newest(entries, self.SOURCE, ARM64)[0])


class NamedTest(unittest.TestCase):
    FACTS = {"versionCode": 261, "versionName": "0.5.6", "minSdk": 29}

    def entry(self, **more):
        source = shape({"id": "xendroidplus", "package": "xendroid.compose.fork", "github": "a/b", **more})
        release = {"version": "XenDroid-v261-6e5400e6", "url": "https://example.org/x.apk", "size": 10, "published": "2026-12-15T00:00:00Z"}
        return entry_for(source, release, self.FACTS, "a" * 64, [])

    def test_a_version_by_what_its_app_says(self):
        self.assertEqual("0.5.6 (261)", self.entry(named=True)["version"])
        self.assertEqual("XenDroid-v261-6e5400e6", self.entry()["version"])


class FirstRunTest(unittest.TestCase):
    def test_the_steps_of_the_source_go_with_its_entry(self):
        entry = with_first_run({"id": "eden", "firstRun": ["old"]}, {"id": "eden", "firstRun": ["keys", "firmware"]})
        self.assertEqual(["keys", "firmware"], entry["firstRun"])

    def test_a_source_without_steps_leaves_none(self):
        self.assertNotIn("firstRun", with_first_run({"id": "melonds", "firstRun": ["keys"]}, {"id": "melonds"}))

    def test_a_step_avalon_has_no_words_for_is_a_problem(self):
        with self.assertRaises(ValueError):
            with_first_run({"id": "x"}, {"id": "x", "firstRun": ["bios"]})


if __name__ == "__main__":
    unittest.main()


class IndexTest(unittest.TestCase):
    RETROARCH = {"index": {"page": "https://buildbot.libretro.com/stable/",
                           "pattern": r'href="/stable/(?P<version>\d+(?:\.\d+)+)/"',
                           "url": "https://buildbot.libretro.com/stable/{version}/android/RetroArch_aarch64.apk"}}
    PPSSPP = {"index": {"page": "https://www.ppsspp.org/download/",
                        "pattern": r"https://www\.ppsspp\.org/files/(?P<version>\d+(?:_\d+)*)/ppsspp\.apk",
                        "url": "https://www.ppsspp.org/files/{version}/ppsspp.apk", "dots": True}}

    def test_the_newest_by_its_numbers_not_by_its_letters(self):
        page = '<a href="/stable/1.9.9/">x</a><a href="/stable/1.22.2/">y</a><a href="/stable/1.22.10/">z</a><a href="/stable/altstore.json">'
        versions = index_versions(page, self.RETROARCH)
        self.assertEqual(["1.22.10", "1.22.2", "1.9.9"], [v for v, _ in versions])
        self.assertEqual("https://buildbot.libretro.com/stable/1.22.10/android/RetroArch_aarch64.apk", versions[0][1])

    def test_underscores_are_points_in_the_name_but_not_in_the_address(self):
        page = ('href="https://www.ppsspp.org/files/1_20_4/ppsspp.apk" href="https://www.ppsspp.org/files/2_0/ppsspp_vr.apk" '
                'href="https://www.ppsspp.org/files/2_0/ppsspp.apk" href="https://www.ppsspp.org/files/2_0/ppsspp.apk"')
        versions = index_versions(page, self.PPSSPP)
        self.assertEqual([("2.0", "https://www.ppsspp.org/files/2_0/ppsspp.apk"), ("1.20.4", "https://www.ppsspp.org/files/1_20_4/ppsspp.apk")], versions)

    def test_days_sort_as_days(self):
        source = {"index": {"pattern": r"/(?P<version>\d{4}-\d{2}-\d{2})-RetroArch_aarch64\.apk", "url": "{version}"}}
        page = "/2026-11-30-RetroArch_aarch64.apk /2026-12-09-RetroArch_aarch64.apk /2026-12-09-RetroArch.apk"
        self.assertEqual(["2026-12-09", "2026-11-30"], [v for v, _ in index_versions(page, source)])


class PpssppBuildsTest(unittest.TestCase):
    SOURCE = {"ppssppBuilds": {"files": "https://builds.ppsspp.org/builds/", "platform": "Android"}}

    def test_the_last_build_and_its_file(self):
        status = {"latest": {"description": "v2.0-5-g8b7632cf1c04", "date": "2026-12-09 23:52:35 +0100",
                             "builds": {"Android": ["ppsspp_v2.0-5-g8b7632cf1c04.apk"], "AndroidVR": ["ppsspp_vr.apk"]}}}
        self.assertEqual(("2.0-5-g8b7632cf1c04", "https://builds.ppsspp.org/builds/v2.0-5-g8b7632cf1c04/ppsspp_v2.0-5-g8b7632cf1c04.apk",
                          "2026-12-09T22:52:35Z"), ppsspp_latest(status, self.SOURCE, ARM64))

    def test_no_file_for_android_is_none(self):
        status = {"latest": {"description": "v2.0", "builds": {"Android": [], "Windows": ["x.zip"]}}}
        self.assertIsNone(ppsspp_latest(status, self.SOURCE, ARM64))


class PreviewsTest(unittest.TestCase):
    SOURCE = {"downloads": "https://github.com/a/b/releases/download/", "previews": True}

    def test_a_preview_is_the_newest_where_the_source_is_the_previews(self):
        entries = [
            {"tag_name": "2128-rc1", "prerelease": True, "published_at": "2026-12-09T00:00:00Z",
             "assets": [{"name": "emu.apk", "browser_download_url": self.SOURCE["downloads"] + "2128-rc1/emu.apk", "size": 5}]},
            {"tag_name": "2127", "assets": [{"name": "emu.apk", "browser_download_url": self.SOURCE["downloads"] + "2127/emu.apk", "size": 5}]},
        ]
        state, release, _ = newest(entries, self.SOURCE, ARM64)
        self.assertEqual(("found", "2128-rc1"), (state, release["version"]))
        state, release, _ = newest(entries, dict(self.SOURCE, previews=False), ARM64)
        self.assertEqual("2127", release["version"])

    def test_a_release_published_again_tells_when_its_file_was_built(self):
        entries = {"tag_name": "nightly-release", "prerelease": True, "published_at": "2023-07-28T00:00:00Z",
                   "assets": [{"name": "melonDS-nightly.apk", "browser_download_url": self.SOURCE["downloads"] + "nightly-release/melonDS-nightly.apk",
                               "size": 5, "updated_at": "2026-12-08T03:00:00Z"}]}
        state, release, _ = newest([entries], self.SOURCE, ARM64)
        self.assertEqual(("found", "2023-07-28T00:00:00Z", "2026-12-08T03:00:00Z"), (state, release["published"], release["file_updated"]))

    def test_a_build_named_after_a_commit_is_named_after_its_day(self):
        self.assertEqual("2026-12-08", dated_version({"version": "1796709313.34de325f73", "published": "2026-12-08T07:01:44+00:00"}))
        self.assertEqual("nightly-release", dated_version({"version": "nightly-release", "published": None}))


class DolphinTest(unittest.TestCase):
    SOURCE = {"dolphinUpdate": {"latest": "https://dolphin-emu.org/update/latest/dev", "system": "Android"}}

    def test_the_file_for_android_of_the_last_build(self):
        answer = {"shortrev": "2609-358", "date": "2026-12-07T18:27:09.620Z", "artifacts": [
            {"system": "Linux x64 (AppImage)", "url": "https://dl.dolphin-emu.org/builds/89/66/dolphin-master-2609-358.AppImage"},
            {"system": "Android", "url": "https://dl.dolphin-emu.org/builds/80/b8/dolphin-master-2609-358.apk"}]}
        self.assertEqual(("2609-358", "https://dl.dolphin-emu.org/builds/80/b8/dolphin-master-2609-358.apk", "2026-12-07T18:27:09Z"),
                         dolphin_latest(answer, self.SOURCE))

    def test_none_for_android_is_none(self):
        self.assertIsNone(dolphin_latest({"shortrev": "2609b", "artifacts": [{"system": "Windows", "url": "x.7z"}]}, self.SOURCE))


class ToTellTest(unittest.TestCase):
    START = datetime.datetime(2026, 12, 23, 12, 0, tzinfo=datetime.timezone.utc)
    SILENT = {"name": "eden", "problem": "HTTP Error 403: Forbidden", "passing": True}
    WRONG_KEY = {"name": "eden", "problem": "1.2 is signed by nobody", "passing": False}

    def told(self, runs):
        """The hours, of runs as (hour, problems), in which the workflow would fail."""
        known, hours = {}, []
        for hour, problems in runs:
            known, telling = to_tell(problems, known, self.START + datetime.timedelta(hours=hour))
            known = json.loads(json.dumps(known))
            if telling:
                hours.append(hour)
        return hours

    def test_a_place_that_does_not_answer_is_told_after_two_days_and_then_each_week(self):
        self.assertEqual([48, 216], self.told([(hour, [self.SILENT]) for hour in range(0, 240, 6)]))

    def test_a_place_that_answers_in_between_is_never_told(self):
        self.assertEqual([], self.told([(hour, [self.SILENT] if hour % 24 else []) for hour in range(0, 240, 6)]))

    def test_a_file_that_is_not_what_its_source_says_is_told_at_once_and_once(self):
        self.assertEqual([0, 168], self.told([(hour, [self.WRONG_KEY]) for hour in range(0, 240, 6)]))
        self.assertEqual([6], self.told([(0, [self.SILENT]), (6, [self.WRONG_KEY]), (12, [self.SILENT]), (18, [self.WRONG_KEY])]))

    def test_one_that_came_back_after_it_was_mended_is_told_again(self):
        self.assertEqual([0, 12], self.told([(0, [self.WRONG_KEY]), (6, []), (12, [self.WRONG_KEY])]))

    def test_the_log_says_what_came_and_what_went(self):
        self.assertEqual("Emulator catalog: flycast 2.8", commit_message(["flycast 2.8"], {"eden": {}}, {}))
        self.assertEqual("Emulator catalog: no good answer for eden; good answer again for dolphin", commit_message([], {"eden": {}}, {"dolphin": {}}))
        self.assertEqual("Emulator catalog: still no good answer for eden", commit_message([], {"eden": {"told": "x"}}, {"eden": {"told": None}}))
        self.assertEqual("Emulator catalog: sources", commit_message([], {"eden": {}}, {"eden": {}}))


class ReadAllTest(unittest.TestCase):
    """What kind of problem each failure is: only the ones of the place wait."""
    SOURCE = {"id": "emu", "package": "org.emu", "github": "a/b", "signers": ["ab"]}
    LAST = {"id": "emu", "package": "org.emu", "version": "2", "versionCode": 20, "url": "https://github.com/a/b/releases/download/2/emu.apk",
            "size": 5, "sha256": "f" * 64}

    def problem(self, last=LAST, answer=None, error=None, package="org.emu", code=21, signed_by=("ab",)):
        release = {"tag_name": "3", "assets": [{"name": "emu.apk", "size": 5,
                                                "browser_download_url": "https://github.com/a/b/releases/download/3/emu.apk"}]}
        facts = {"package": package, "versionCode": code, "versionName": "3", "minSdk": 29, "signedBy": list(signed_by)}
        problems = []
        with mock.patch.object(emulator_catalog, "fetch", side_effect=error, return_value=answer or json.dumps([release])), \
                mock.patch.object(emulator_catalog, "download", return_value=("app.apk", "e" * 64)), \
                mock.patch.object(emulator_catalog, "read_apk", return_value=facts):
            entries = emulator_catalog.read_all([self.SOURCE], {"emu": last} if last else {}, None, ARM64, ("aapt2", "apksigner"), [], problems, [])
        if not problems:
            return None
        self.assertEqual([last] if last else [], entries)
        return problems[0]["passing"]

    def test_a_good_file_is_no_problem(self):
        self.assertIsNone(self.problem())

    def test_what_mends_itself_waits(self):
        forbidden = urllib.error.HTTPError("https://api.github.com/", 403, "Forbidden", {}, io.BytesIO())
        self.assertTrue(self.problem(error=forbidden))
        self.assertTrue(self.problem(error=TimeoutError()))
        self.assertTrue(self.problem(answer="<html>Back soon</html>"))
        self.assertTrue(self.problem(answer="[]"))
        self.assertTrue(self.problem(code=19))
        self.assertFalse(self.problem(last=None, error=forbidden))

    def test_what_is_not_as_its_source_says_does_not(self):
        self.assertFalse(self.problem(package="org.other"))
        self.assertFalse(self.problem(signed_by=("cd",)))
        self.assertFalse(self.problem(code=None))
        self.assertFalse(self.problem(error=KeyError("tag_name")))
