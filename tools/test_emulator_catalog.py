"""The choices of emulator_catalog.py, the same as Avalon's own (EmulatorSourcesTest). python3 -m unittest discover tools"""

import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from emulator_catalog import newest, pick, with_first_run  # noqa: E402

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

    def test_files_from_elsewhere_do_not_count(self):
        entries = [{"tag_name": "1", "assets": [{"name": "x.apk", "browser_download_url": "https://elsewhere/x.apk", "size": 3}]}]
        self.assertEqual("none", newest(entries, self.SOURCE, ARM64)[0])

    def test_two_apps_and_nothing_to_tell_them_apart(self):
        entries = [{"tag_name": "1", "assets": [self.asset("a13.apk"), self.asset("a15.apk")]}]
        self.assertEqual("unclear", newest(entries, self.SOURCE, ARM64)[0])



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
