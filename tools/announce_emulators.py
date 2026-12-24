"""
Tells Discord about new versions of the emulators Avalon installs: posts them in #emulator-updates,
through the webhook of that channel. The workflow "Emulator catalog" runs it after it publishes a
catalog, with the one there was before.

Only the normal versions: the nightly builds are new almost every day. For the same reason, an
emulator that numbers each of its builds ("builds" in emulators/sources.json) is told when the
version its app says changes, not on every build.

    announce_emulators.py text BEFORE AFTER SOURCES
        Prints what would be posted, or nothing when there is nothing to tell, and posts nothing.

    announce_emulators.py post BEFORE AFTER SOURCES
        Posts it. The webhook is in DISCORD_WEBHOOK, and it is never printed: whoever has it can
        write in the channel.
"""

import json
import os
import pathlib
import re
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import announce  # noqa: E402

# A version as its makers write it. Anything else is not told: it would go out in the name of Avalon.
VERSION = re.compile(r"[\w.+-][\w.+ -]{0,39}( \(\d{1,12}\))?")

# What goes before the number, as Avalon leaves it out: "duo-v0.14.0", "XenDroid-c4f6863".
NAMED = re.compile(r"[A-Za-z][A-Za-z_-]*[-_]v?(?=\d|[0-9a-fA-F]{7})")
STAGES = {"alpha", "beta", "rc", "pre", "preview", "nightly", "dev", "canary", "test"}
# What git says of a build after a tag: "v2.7-1-g44e4c7b50".
DESCRIBED = re.compile(r"-\d+-g[0-9a-f]{7,40}$")
# The commit and the number of a build, after the version they are of: "0.6.7+f394f5d94.11916".
BUILT = re.compile(r"(?<=\d)\+[0-9a-f]{7,40}\.(\d+)$")


def shown(version):
    """[version] as Avalon shows it to the player (EmulatorVersions.shown in the app)."""
    version = DESCRIBED.sub("", version.strip()) or version
    version = re.sub(r"^v(?=\d)", "", version)
    if BUILT.search(version):
        return BUILT.sub(r" (\1)", version)
    named = NAMED.match(version)
    if not named or named[0].rstrip("-_v").lower() in STAGES:
        return version
    return re.sub(r"(?<=\d)_(?=\d)", ".", version[named.end():]).replace("_", " ") or version


def told(entry, source):
    """The version of [entry] to tell, or None when it is not one that can be."""
    version = shown((entry.get("versionName") if source.get("builds") else entry.get("version")) or "")
    return version if VERSION.fullmatch(version) else None


def news(before, after, sources):
    """One line for each emulator with another version than it had, by name."""
    had = {entry["id"]: entry for entry in before.get("emulators", [])}
    by_id = {source["id"]: source for source in sources["sources"]}
    lines = []
    for entry in after.get("emulators", []):
        source = by_id.get(entry["id"])
        if source is None:
            continue
        version = told(entry, source)
        last = had.get(entry["id"])
        if version is None or (last is not None and told(last, source) == version):
            continue
        line = f"- **{source['name']}** {version.replace('_', chr(92) + '_')} · [its page](<{entry['page']}>)"
        if last is None:
            line += ". New in Avalon: now it can install it for you."
        lines.append((source["name"].lower(), line))
    return [line for _, line in sorted(lines)]


def messages(before, after, sources):
    lines = news(before, after, sources)
    if not lines:
        return []
    heading = "**New emulator version**" if len(lines) == 1 else "**New emulator versions**"
    return announce.split("\n".join([heading, *lines, "Update from Avalon: Settings › Emulators › Updates."]))


def main(arguments):
    if len(arguments) != 4 or arguments[0] not in ("text", "post"):
        raise SystemExit(__doc__)
    found = messages(*(json.loads(pathlib.Path(path).read_text(encoding="utf-8")) for path in arguments[1:]))
    if not found:
        print("No new version to tell.")
        return
    print("\n\n--- next message ---\n\n".join(found))
    if arguments[0] == "text":
        return
    webhook = os.environ.get("DISCORD_WEBHOOK", "").strip()
    if not webhook:
        print("::warning title=Emulator updates::Not told on Discord: the secret DISCORD_EMULATORS_WEBHOOK is missing")
        return
    if not announce.WEBHOOK.fullmatch(webhook):
        raise SystemExit("::error::DISCORD_WEBHOOK is not the address of a webhook of Discord")
    for content in found:
        print(f"Posted {announce.send(webhook, content)}, {len(content)} characters")


if __name__ == "__main__":
    main(sys.argv[1:])
