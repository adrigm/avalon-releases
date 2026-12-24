"""What Discord is told of the emulators (announce_emulators.py). python3 -m unittest discover -s tools"""

import json
import os
import pathlib
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from announce_emulators import messages, news, shown  # noqa: E402

SOURCES = {"sources": [
    {"id": "ppsspp", "name": "PPSSPP"},
    {"id": "gbads", "name": "GBA DS"},
    {"id": "vita3k", "name": "Vita3K", "builds": True},
]}


def catalog(*entries, nightly=()):
    def entry(sid, version, name=None):
        return {"id": sid, "version": version, "versionName": name or version, "page": f"https://example.org/{sid}"}
    return {"emulators": [entry(*e) for e in entries], "nightly": [entry(*e) for e in nightly]}


class AnnounceEmulatorsTest(unittest.TestCase):

    def test_versions_as_avalon_shows_them(self):
        for version, expected in {
            "2.0.2": "2.0.2",
            "v2.7": "2.7",
            "v2.7-1-g44e4c7b50": "2.7",
            "duo-v0.14.0": "0.14.0",
            "XenDroid-c4f6863": "c4f6863",
            "AZAHAR_PLUS_2127_1_A": "2127.1 A",
            "333d9c782": "333d9c782",
            "beta-3": "beta-3",
            "2609b": "2609b",
            "v0.6.7+f394f5d94.11916": "0.6.7 (11916)",
            "0.5.6 (261)": "0.5.6 (261)",
            "1.2+extra": "1.2+extra",
        }.items():
            self.assertEqual(expected, shown(version), version)

    def test_only_what_changed_by_name(self):
        before = catalog(("ppsspp", "2.0.1"), ("gbads", "1.9.4"), ("vita3k", "4713", "0.2.1"))
        after = catalog(("ppsspp", "2.0.2"), ("gbads", "1.9.5"), ("vita3k", "4713", "0.2.1"))
        self.assertEqual([
            "- **GBA DS** 1.9.5 · [its page](<https://example.org/gbads>)",
            "- **PPSSPP** 2.0.2 · [its page](<https://example.org/ppsspp>)",
        ], news(before, after, SOURCES))

    def test_one_message_with_where_to_update(self):
        told = messages(catalog(("ppsspp", "2.0.1")), catalog(("ppsspp", "2.0.2")), SOURCES)
        self.assertEqual(["**New emulator version**\n"
                          "- **PPSSPP** 2.0.2 · [its page](<https://example.org/ppsspp>)\n"
                          "Update from Avalon: Settings › Emulators › Updates."], told)

    def test_nothing_to_tell(self):
        same = catalog(("ppsspp", "2.0.2"))
        self.assertEqual([], messages(same, same, SOURCES))

    def test_nightly_builds_are_not_told(self):
        before = catalog(("ppsspp", "2.0.2"), nightly=[("ppsspp", "2.0.1-9")])
        after = catalog(("ppsspp", "2.0.2"), nightly=[("ppsspp", "2.0.2-1")])
        self.assertEqual([], news(before, after, SOURCES))

    def test_numbered_builds_only_when_the_app_says_another_version(self):
        before = catalog(("vita3k", "4713", "0.2.1"))
        self.assertEqual([], news(before, catalog(("vita3k", "4715", "0.2.1")), SOURCES))
        self.assertEqual(["- **Vita3K** 0.2.2 · [its page](<https://example.org/vita3k>)"],
                         news(before, catalog(("vita3k", "4720", "0.2.2")), SOURCES))

    def test_a_version_with_the_number_of_its_build(self):
        before = catalog(("ppsspp", "0.6.7+f394f5d94.11916"))
        self.assertEqual(["- **PPSSPP** 0.6.7 (11920) · [its page](<https://example.org/ppsspp>)"],
                         news(before, catalog(("ppsspp", "0.6.7+0a1b2c3d4.11920")), SOURCES))

    def test_an_emulator_new_in_the_catalog(self):
        told = news(catalog(("ppsspp", "2.0.2")), catalog(("ppsspp", "2.0.2"), ("gbads", "1.9.5")), SOURCES)
        self.assertEqual(["- **GBA DS** 1.9.5 · [its page](<https://example.org/gbads>). "
                          "New in Avalon: now it can install it for you."], told)

    def test_a_version_that_is_not_one_is_not_told(self):
        before = catalog(("ppsspp", "2.0.2"))
        for version in ("2.0.3 [free](https://example.net)", "@everyone", "2.0.3\n# Hello", "x" * 60, "2.0.3 (free)"):
            self.assertEqual([], news(before, catalog(("ppsspp", version)), SOURCES), version)

    def test_every_source_has_its_name(self):
        path = pathlib.Path(__file__).resolve().parent.parent / "emulators" / "sources.json"
        for source in json.loads(path.read_text(encoding="utf-8"))["sources"]:
            self.assertTrue(source.get("name"), source["id"])


if __name__ == "__main__":
    unittest.main()
