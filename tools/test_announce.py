"""What Discord is told of a version (announce.py). python3 -m unittest discover -s tools"""

import os
import pathlib
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from announce import LIMIT, WEBHOOK, first_sentence, messages, page, split  # noqa: E402

BODY = """**Avalon 0.9.0-beta.28** · beta channel

### What's new since 0.9.0-beta.27

- Fix: saves larger than 4 MB now download from RomM. They uploaded fine but never came back down.
- Avalon is a smaller download, 157 MB instead of 180, and it opens faster.
- DuckStation now opens games from their .m3u playlist or game_1.cue sheet. Before, it stopped at “Failed to open CD image”.

---
APK SHA-256: `92b6`
"""


class AnnounceTest(unittest.TestCase):

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.texts = pathlib.Path(folder.name)

    def test_the_page_of_the_website(self):
        self.assertEqual("https://avalon-launcher.com/news/avalon-0-9-0-beta-28", page("v0.9.0-beta.28"))
        self.assertEqual("https://avalon-launcher.com/news/avalon-1-0-0", page("v1.0.0"))
        with self.assertRaises(SystemExit):
            page("main")

    def test_the_text_written_by_hand_goes_as_it_is(self):
        (self.texts / "v0.9.0-beta.28.md").write_text("**Avalon 0.9.0 beta 28 is out** 🔧\n\n- **Smaller**\n", encoding="utf-8")
        self.assertEqual(
            ["**Avalon 0.9.0 beta 28 is out** 🔧\n\n- **Smaller**\n\n"
             "Update from the notice on Home, or download it: <https://avalon-launcher.com/download>\n"
             "Release notes: <https://avalon-launcher.com/news/avalon-0-9-0-beta-28>"],
            messages("v0.9.0-beta.28", BODY, True, self.texts))

    def test_without_it_the_first_sentences_with_the_fixes_last(self):
        self.assertEqual(
            ["**Avalon 0.9.0 beta 28 is out** 🎮\n\n"
             "- Avalon is a smaller download, 157 MB instead of 180, and it opens faster.\n"
             "- DuckStation now opens games from their .m3u playlist or game\\_1.cue sheet.\n"
             "- Fix: saves larger than 4 MB now download from RomM.\n\n"
             "Update from the notice on Home, or download it here, with its release notes: "
             "<https://github.com/adrigm/avalon-releases/releases/tag/v0.9.0-beta.28>"],
            messages("v0.9.0-beta.28", BODY, False, self.texts))

    def test_a_long_page_is_one_message_that_says_what_it_leaves_out(self):
        body = "\n".join(f"- Point {number} is {'long ' * 20}and ends. More." for number in range(40))
        told = messages("v0.9.0-beta.28", body, True, self.texts)
        self.assertEqual(1, len(told))
        self.assertLessEqual(len(told[0]), LIMIT)
        self.assertRegex(told[0], r"- …and \d+ more changes in the release notes\.")

    def test_a_page_that_tells_nothing_stops_it(self):
        with self.assertRaises(SystemExit):
            messages("v0.9.0-beta.28", "**Avalon**", True, self.texts)

    def test_a_long_text_is_cut_between_lines(self):
        lines = [f"- {number} {'x' * 300}" for number in range(12)]
        told = split("\n".join(lines))
        self.assertEqual(lines, "\n".join(told).splitlines())
        self.assertTrue(all(len(message) <= LIMIT for message in told))

    def test_the_first_sentence(self):
        self.assertEqual("It stopped at “Failed.”", first_sentence("It stopped at “Failed.” Now it opens."))
        self.assertEqual("Only one", first_sentence("Only one"))

    def test_only_a_webhook_of_discord_is_taken(self):
        self.assertTrue(WEBHOOK.fullmatch("https://discord.com/api/webhooks/123/a-B_c"))
        self.assertFalse(WEBHOOK.fullmatch("https://example.com/api/webhooks/123/abc"))
        self.assertFalse(WEBHOOK.fullmatch("https://discord.com/api/webhooks/123/abc/github"))


if __name__ == "__main__":
    unittest.main()
