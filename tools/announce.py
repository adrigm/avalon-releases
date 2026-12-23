"""
Tells Discord about a new version of Avalon: posts what it brings in #announcements, through the
webhook of that channel. The workflow "Announce on Discord" runs it when a release is published.

The text is announcements/<tag>.md, a short one written by hand that comes with the version. Without
it, the first sentence of each point of the page of the release, as many as fit in one message, what
is new before what is fixed. The links go at the end of either: to the website once its article about
the version is up, to the page of the release until then.

    announce.py page TAG
        Prints the address of the article of the website about the version.

    announce.py text TAG BODY_FILE [--website]
        Prints what would be posted, and posts nothing.

    announce.py post TAG BODY_FILE [--website]
        Posts it. The webhook is in DISCORD_WEBHOOK, and it is never printed: whoever has it can
        write in the channel.
"""

import json
import os
import pathlib
import re
import sys
import time
import urllib.error
import urllib.request

WEBSITE = "https://avalon-launcher.com"
RELEASES = "https://github.com/adrigm/avalon-releases/releases/tag"
TEXTS = pathlib.Path(__file__).resolve().parent.parent / "announcements"

# How long a message may be. Discord takes 2000 characters, and may count an emoji as more than one.
LIMIT = 1980

WEBHOOK = re.compile(r"https://(?:(?:ptb|canary)\.)?discord(?:app)?\.com/api/(?:v\d+/)?webhooks/\d+/[\w-]+")
TAG = re.compile(r"v(\d+\.\d+\.\d+)(?:-beta\.(\d+))?")


def version(tag):
    """The number and the beta of [tag]: ("0.9.0", "28"), or ("0.9.0", None) for a stable version."""
    match = TAG.fullmatch(tag)
    if not match:
        raise SystemExit(f"::error::{tag} is not the tag of a version of Avalon")
    return match[1], match[2]


def name(tag):
    number, beta = version(tag)
    return f"Avalon {number} beta {beta}" if beta else f"Avalon {number}"


def page(tag):
    return f"{WEBSITE}/news/{name(tag).lower().replace(' ', '-').replace('.', '-')}"


def links(tag, website):
    """The last lines of the message. In < >, so that Discord draws no card under it for each one."""
    if website:
        return (f"Update from the notice on Home, or download it: <{WEBSITE}/download>\n"
                f"Release notes: <{page(tag)}>")
    return f"Update from the notice on Home, or download it here, with its release notes: <{RELEASES}/{tag}>"


def points(body):
    """The points of the page of a release, without their dash."""
    return [line.strip()[2:].strip() for line in body.splitlines() if line.strip().startswith("- ")]


def first_sentence(point):
    whole = re.match(r".*?[.!?][”\"’)]?(?=\s+[A-Z0-9“\"‘(]|\s*$)", point)
    sentence = whole[0] if whole else point
    # The notes are plain text: what Discord reads as format is not.
    return re.sub(r"([*_~`|\\])", r"\\\1", sentence)


def summary(tag, body, room):
    """What the version brings, from the page of its release, in at most [room] characters."""
    told = [first_sentence(point) for point in points(body)]
    if not told:
        raise SystemExit(f"::error::The page of {tag} tells nothing new, and there is no announcements/{tag}.md")
    told.sort(key=lambda sentence: sentence.startswith("Fix"))
    heading = f"**{name(tag)} is out** 🎮\n"
    for kept in range(len(told), -1, -1):
        rest = len(told) - kept
        lines = [f"- {sentence}" for sentence in told[:kept]]
        if rest:
            lines.append(f"- …and {rest} more {'change' if rest == 1 else 'changes'} in the release notes.")
        text = "\n".join([heading, *lines])
        if len(text) <= room:
            return text
    raise SystemExit(f"::error::Not even the heading of {tag} fits")


def split(text):
    """[text] in messages of LIMIT characters at most, cut between lines."""
    messages, current = [], ""
    for line in text.splitlines():
        if len(line) > LIMIT:
            raise SystemExit(f"::error::A line of the announcement is {len(line)} characters long, and a message takes {LIMIT}")
        longer = f"{current}\n{line}" if current else line
        if len(longer) > LIMIT:
            messages.append(current.rstrip())
            current = line
        else:
            current = longer
    return [message for message in [*messages, current.rstrip()] if message.strip()]


def messages(tag, body, website, texts=TEXTS):
    end = "\n\n" + links(tag, website)
    written = texts / f"{tag}.md"
    text = written.read_text(encoding="utf-8").strip() if written.is_file() else ""
    return split((text or summary(tag, body, LIMIT - len(end))) + end)


def send(webhook, content):
    """Posts a message, and waits when Discord asks to."""
    data = json.dumps({
        "content": content,
        "username": "Avalon",
        "avatar_url": f"{WEBSITE}/icon-512.png",
        # An announcement notifies nobody by name, whatever its text says.
        "allowed_mentions": {"parse": []},
    }).encode("utf-8")
    for attempt in range(5):
        request = urllib.request.Request(f"{webhook}?wait=true", data=data, method="POST", headers={
            "Content-Type": "application/json",
            # Discord turns away the name Python gives itself.
            "User-Agent": "DiscordBot (https://github.com/adrigm/avalon-releases, 1.0)",
        })
        try:
            with urllib.request.urlopen(request, timeout=30) as answer:
                return json.load(answer)["id"]
        except urllib.error.HTTPError as error:
            said = error.read().decode("utf-8", "replace")
            if error.code != 429 and error.code < 500:
                raise SystemExit(f"::error::Discord did not take the message ({error.code}): {said[:300]}") from None
            try:
                wait = float(json.loads(said)["retry_after"])
            except (ValueError, KeyError, TypeError):
                wait = 5 * (attempt + 1)
            print(f"Discord answered {error.code}: again in {wait:.0f} s")
            time.sleep(min(wait, 60))
    raise SystemExit("::error::Discord did not take the message after five tries")


def main(arguments):
    website = "--website" in arguments
    arguments = [argument for argument in arguments if argument != "--website"]
    if len(arguments) == 2 and arguments[0] == "page":
        print(page(arguments[1]))
        return
    if len(arguments) != 3 or arguments[0] not in ("text", "post"):
        raise SystemExit(__doc__)
    action, tag, body = arguments
    told = messages(tag, pathlib.Path(body).read_text(encoding="utf-8"), website)
    if action == "text":
        print("\n\n--- next message ---\n\n".join(told))
        return
    webhook = os.environ.get("DISCORD_WEBHOOK", "").strip()
    if not WEBHOOK.fullmatch(webhook):
        raise SystemExit("::error::DISCORD_WEBHOOK is missing, or is not the address of a webhook of Discord")
    for content in told:
        print(f"Posted {send(webhook, content)}, {len(content)} characters")


if __name__ == "__main__":
    main(sys.argv[1:])
