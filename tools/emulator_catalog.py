#!/usr/bin/env python3
"""
Writes the catalog of emulators Avalon installs and updates: for each source in sources.json, the
newest version its makers published, the one file of it for a handheld, and what that file is,
read from the file itself (package, version code, key it is signed with, SHA-256). The sources in
"nightly" are the builds some makers publish every day: they go to the catalog's own "nightly" list,
which Avalon only reads for a player who asked for them.

A source lists its versions in one of three ways: as GitHub lists the releases of a repository
("github", or "feed" with the same shape), as links on a page of its makers ("index": the page, a
pattern with the version in it, and the address of the file of a version), or as the build server
of PPSSPP ("ppssppBuilds") or the update service of Dolphin ("dolphinUpdate") tell their last build.

    python3 -I tools/emulator_catalog.py emulators/sources.json emulators/catalog.json [emulators/problems.json]

Only files not seen before are downloaded. A new file that is not what its source says (another
package, another key, another size or digest) is left out: the last good one stays in the catalog.

The problems someone has to look at are written to problems.txt (in CATALOG_REPORTS, or here) for the
workflow to fail on, as each failed run is an email. A file that is not what its source says is one at
once. A place that does not answer, or that shows an older version than before, mostly mends itself by
the next run: it is one when it lasts longer than PATIENCE. problems.json remembers since when each
problem is there and when it was last told, so the same one is not told again until REMINDER has
passed. Without that file, as on a pull request, only the first kind counts, and always.

Needs aapt2 and apksigner from the Android build tools (found under ANDROID_HOME). GITHUB_TOKEN,
when set, is sent to api.github.com and nowhere else.
"""

import datetime
import email.utils
import glob
import hashlib
import http.client
import json
import os
import re
import ssl
import subprocess
import sys
import tempfile
import urllib.error
import urllib.request

USER_AGENT = "Avalon-emulator-catalog (+https://github.com/adrigm/avalon-releases)"
MOST_BYTES = 1024 * 1024 * 1024
MOST_EARLIER = 20
RELEASES_ASKED = 10
# The kinds of question an emulator asks the first time it opens that Avalon has words for.
FIRST_RUN_STEPS = ("notifications", "permissions", "userFolder", "gamesFolder", "keys", "firmware", "ownCopy")
# How long a place may go without answering well before someone has to look: some eight runs.
PATIENCE = datetime.timedelta(days=2)
# How long before a problem still there is told again.
REMINDER = datetime.timedelta(days=7)
MOMENT = "%Y-%m-%dT%H:%M:%SZ"


class Passing(Exception):
    """A problem of the place a version is read from, not of the version: it mostly mends itself."""


PASSING = (Passing, urllib.error.URLError, http.client.HTTPException, ConnectionError, TimeoutError, ssl.SSLError, json.JSONDecodeError)


# --- Asking -------------------------------------------------------------------------------------

def fetch(url, token=None):
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"})
    if token and url.startswith("https://api.github.com/"):
        request.add_header("Authorization", "Bearer " + token)
        request.add_header("X-GitHub-Api-Version", "2022-11-28")
    with urllib.request.urlopen(request, timeout=60) as answer:
        return answer.read().decode("utf-8")


def download(url, size, folder):
    """The file at url, into folder, with its SHA-256. Refuses one bigger than it was said to be."""
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    path = os.path.join(folder, "app.apk")
    digest = hashlib.sha256()
    got = 0
    with urllib.request.urlopen(request, timeout=120) as answer, open(path, "wb") as out:
        while True:
            chunk = answer.read(1024 * 1024)
            if not chunk:
                break
            got += len(chunk)
            if got > size or got > MOST_BYTES:
                raise ValueError("more bytes than the %d it was said to have" % size)
            digest.update(chunk)
            out.write(chunk)
    if got != size:
        raise Passing("cut short: %d bytes, not %d" % (got, size))
    return path, digest.hexdigest()


def head(url):
    """The size of the file at url and when it last changed, as its server says, without downloading it."""
    request = urllib.request.Request(url, method="HEAD", headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(request, timeout=60) as answer:
        size = int(answer.headers.get("Content-Length") or 0)
        modified = answer.headers.get("Last-Modified")
    published = None
    if modified:
        published = email.utils.parsedate_to_datetime(modified).astimezone(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    return size, published


# --- Which file -----------------------------------------------------------------------------------

def processor_of(name):
    text = name.lower()
    if "x86_64" in text or "x86-64" in text or "amd64" in text:
        return "x86_64"
    if "x86" in text:
        return "x86"
    if "arm64" in text or "aarch64" in text:
        return "arm64"
    if "armeabi" in text or "armv7" in text or "arm32" in text:
        return "arm32"
    return None


def pick(names, prefer, abis, avoid=None):
    """The one of the apps of a version that is for the handheld, as Avalon picks it. None when unclear."""
    runs = []
    for abi in abis:
        kind = processor_of(abi)
        if kind and kind not in runs:
            runs.append(kind)
    left = [i for i, name in enumerate(names) if processor_of(name) is None or not runs or processor_of(name) in runs]
    ranks = [runs.index(processor_of(names[i])) for i in left if processor_of(names[i]) in runs]
    if ranks:
        best = runs[min(ranks)]
        left = [i for i in left if processor_of(names[i]) in (None, best)]
    if avoid:
        left = [i for i in left if avoid.lower() not in names[i].lower()]
    if prefer:
        preferred = [i for i in left if prefer.lower() in names[i].lower()]
        if preferred:
            left = preferred
    played = [i for i in left if "debug" not in names[i].lower()]
    if played:
        left = played
    return left[0] if len(left) == 1 else None


def digest_of(asset):
    text = (asset.get("digest") or "").lower()
    if not text.startswith("sha256:"):
        return None
    value = text.split(":", 1)[1]
    return value if re.fullmatch(r"[0-9a-f]{64}", value) else None


def newest_first(entries):
    """
    The versions by when they were published, the last one first. As they are listed where one of
    them does not say: XenDroid's 0b11201 came five hours after c4f6863, and GitHub lists it under it.
    """
    try:
        moments = [datetime.datetime.fromisoformat(entry["published_at"].replace("Z", "+00:00")).timestamp() for entry in entries]
    except (KeyError, AttributeError, ValueError):
        return entries
    return [entry for _, entry in sorted(zip(moments, entries), key=lambda pair: pair[0], reverse=True)]


def newest(entries, source, abis):
    """
    ("found", release, earlier digests), ("unclear", None, None) or ("none", None, None), from the
    versions as GitHub tells them: drafts never, previews only when published before the version
    found, unless the source is the previews of its makers ("previews").
    """
    found = None
    earlier = []
    downloads = source["downloads"]
    for release in newest_first([entry for entry in entries if isinstance(entry, dict) and not entry.get("draft")]):
        if release.get("prerelease") and found is None and not source.get("previews"):
            continue
        apps = []
        seen = set()
        for asset in release.get("assets") or []:
            name = asset.get("name") or ""
            url = asset.get("browser_download_url") or ""
            if not name.lower().endswith(".apk") or not url.startswith(downloads):
                continue
            key = digest_of(asset) or name
            if key in seen:
                continue
            seen.add(key)
            apps.append(asset)
        if not apps:
            continue
        index = pick([a.get("name") or "" for a in apps], source.get("prefer"), abis, source.get("avoid"))
        if found is not None:
            if index is not None and digest_of(apps[index]):
                earlier.append(digest_of(apps[index]))
            continue
        if index is None:
            return "unclear", None, None
        asset = apps[index]
        size = asset.get("size") or 0
        version = (release.get("tag_name") or release.get("name") or "").strip()
        if version.startswith("v"):
            version = version[1:]
        if size <= 0 or not version:
            return "none", None, None
        found = {
            "version": version,
            "url": asset["browser_download_url"],
            "size": size,
            "published_sha256": digest_of(asset),
            "published": release.get("published_at") or release.get("created_at"),
            # A release published again and again under one tag keeps its first date: its file says when it was built.
            "file_updated": asset.get("updated_at"),
        }
    if found is None:
        return "none", None, None
    return "found", found, [d for d in earlier if d != found["published_sha256"]]


def number_key(version):
    """A version as numbers to sort by: "1.22.2" before "1.22.10", "2026-12-09" after "2026-11-30"."""
    return [int(part) for part in re.findall(r"\d+", version)]


def index_versions(page, source):
    """The versions a page of the makers links to, newest first, each as (its name, the address of its file)."""
    index = source["index"]
    found = {}
    for match in re.finditer(index["pattern"], page):
        raw = match.group("version")
        found[raw] = index["url"].format(version=raw)
    ordered = sorted(found.items(), key=lambda item: number_key(item[0]), reverse=True)
    return [(raw.replace("_", ".") if index.get("dots") else raw, url) for raw, url in ordered]


def ppsspp_latest(status, source, abis):
    """
    The last build PPSSPP's build server finished, as (version, address of its file, when it was
    made), or None when it has no file for Android that can be told for a handheld.
    """
    builds = source["ppssppBuilds"]
    latest = status.get("latest") or {}
    description = (latest.get("description") or "").strip()
    files = (latest.get("builds") or {}).get(builds.get("platform", "Android")) or []
    index = pick(files, source.get("prefer"), abis, source.get("avoid"))
    if not description or index is None:
        return None
    made = None
    if latest.get("date"):
        made = datetime.datetime.strptime(latest["date"], "%Y-%m-%d %H:%M:%S %z").astimezone(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    version = description[1:] if description.startswith("v") else description
    return version, builds["files"] + description + "/" + files[index], made


def dolphin_latest(answer, source):
    """The version Dolphin's update service says is the last of its track, as (version, address of the file for Android, when it was made)."""
    system = source["dolphinUpdate"].get("system", "Android")
    version = (answer.get("shortrev") or "").strip()
    urls = [a.get("url") for a in answer.get("artifacts") or [] if a.get("system") == system and (a.get("url") or "").endswith(".apk")]
    if not version or len(urls) != 1:
        return None
    made = None
    if answer.get("date"):
        made = datetime.datetime.fromisoformat(answer["date"].replace("Z", "+00:00")).astimezone(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    return version, urls[0], made


def dated_version(release):
    """The name of a build named after a commit, or published again and again under one tag: the day it was published."""
    return (release.get("published") or "")[:10] or release["version"]


def listed(source, token, abis):
    """("found", release, earlier digests), ("unclear", …) or ("none", …), however the source lists its versions."""
    if "index" in source:
        versions = index_versions(fetch(source["index"]["page"]), source)
        if not versions:
            return "none", None, None
        version, url = versions[0]
        size, published = head(url)
        release = {"version": version, "url": url, "size": size, "published_sha256": None, "published": published}
    elif "ppssppBuilds" in source or "dolphinUpdate" in source:
        if "ppssppBuilds" in source:
            latest = ppsspp_latest(json.loads(fetch(source["ppssppBuilds"]["status"])), source, abis)
        else:
            latest = dolphin_latest(json.loads(fetch(source["dolphinUpdate"]["latest"])), source)
        if latest is None:
            return "none", None, None
        version, url, made = latest
        size, published = head(url)
        release = {"version": version, "url": url, "size": size, "published_sha256": None, "published": made or published}
    else:
        answer = json.loads(fetch(source["feed"], token))
        state, release, earlier = newest(answer if isinstance(answer, list) else [answer], source, abis)
        if state != "found":
            return state, None, None
        if source.get("tag") and release.get("file_updated"):
            release = dict(release, published=release["file_updated"])
        release.pop("file_updated", None)
        if source.get("dated"):
            release = dict(release, version=dated_version(release))
        return state, release, earlier
    if release["size"] <= 0:
        raise Passing("its server does not say how big %s is" % url)
    if not url.startswith(source["downloads"]):
        raise ValueError("%s is not under %s" % (url, source["downloads"]))
    return "found", release, []


# --- What a file is -------------------------------------------------------------------------------

def build_tool(name):
    home = os.environ.get("ANDROID_HOME") or os.environ.get("ANDROID_SDK_ROOT") or ""
    candidates = sorted(glob.glob(os.path.join(home, "build-tools", "*", name)), key=version_key)
    if not candidates:
        raise SystemExit("No %s under %s/build-tools" % (name, home))
    return candidates[-1]


def version_key(path):
    folder = os.path.basename(os.path.dirname(path))
    return [int(part) if part.isdigit() else -1 for part in re.split(r"[.\-]", folder)]


def read_apk(path, aapt2, apksigner):
    badging = subprocess.run([aapt2, "dump", "badging", path], capture_output=True, text=True, timeout=120)
    line = next((l for l in badging.stdout.splitlines() if l.startswith("package:")), "")
    package = re.search(r"name='([^']*)'", line)
    code = re.search(r"versionCode='(\d+)'", line)
    name = re.search(r"versionName='([^']*)'", line)
    sdk = re.search(r"^(?:minSdkVersion|sdkVersion):'(\d+)'", badging.stdout, re.M)
    certs = subprocess.run([apksigner, "verify", "--print-certs", path], capture_output=True, text=True, timeout=120)
    signers = sorted(set(re.findall(r"certificate SHA-256 digest: ([0-9a-f]{64})", certs.stdout)))
    if certs.returncode != 0:
        signers = []
    return {
        "package": package.group(1) if package else None,
        "versionCode": int(code.group(1)) if code else None,
        "versionName": name.group(1) if name else None,
        "minSdk": int(sdk.group(1)) if sdk else None,
        "signedBy": signers,
    }


# --- The catalog ----------------------------------------------------------------------------------

def shape(source):
    """Fills in what a GitHub source leaves out."""
    source = dict(source)
    repository = source.get("github")
    if repository and source.get("tag"):
        # One release its makers publish again and again under the same tag.
        source.setdefault("feed", "https://api.github.com/repos/%s/releases/tags/%s" % (repository, source["tag"]))
        source.setdefault("page", "https://github.com/%s/releases/tag/%s" % (repository, source["tag"]))
    if repository:
        source.setdefault("feed", "https://api.github.com/repos/%s/releases?per_page=%d" % (repository, RELEASES_ASKED))
        source.setdefault("downloads", "https://github.com/%s/releases/download/" % repository)
        source.setdefault("page", "https://github.com/%s/releases/latest" % repository)
        source.setdefault("shown", "github.com/%s" % repository)
    return source


def entry_for(source, release, file_facts, sha256, earlier):
    version = release["version"]
    if source.get("named"):
        # Its tag is the number of the build and its commit: the player knows it by what its app says.
        version = "%s (%d)" % (file_facts["versionName"] or version, file_facts["versionCode"])
    entry = {
        "id": source["id"],
        "package": source["package"],
        "version": version,
        "versionCode": file_facts["versionCode"],
        "versionName": file_facts["versionName"],
        "minSdk": file_facts["minSdk"],
        "url": release["url"],
        "size": release["size"],
        "sha256": sha256,
        "published": release["published"],
        "signers": source.get("signers", []),
        "page": source["page"],
        "shown": source["shown"],
        "earlier": earlier[:MOST_EARLIER],
    }
    return with_first_run(entry, source)


def with_first_run(entry, source):
    """What the emulator asks the first time it opens, when its source says: Avalon tells it before."""
    entry = dict(entry)
    entry.pop("firstRun", None)
    steps = source.get("firstRun")
    if steps is not None:
        unknown = [step for step in steps if step not in FIRST_RUN_STEPS]
        if unknown:
            raise ValueError("first run steps Avalon does not know: %s" % ", ".join(unknown))
        entry["firstRun"] = list(steps)
    return entry


def merge_earlier(*lists, leave_out=None):
    merged = []
    for values in lists:
        for value in values or []:
            if value and value != leave_out and value not in merged:
                merged.append(value)
    return merged


def read_all(raws, before, token, abis, tools, lines, problems, news, label=""):
    """The entries of a list of sources: each new file downloaded and checked, a source that fails keeping its last good entry."""
    aapt2, apksigner = tools
    entries = []
    for raw in raws:
        source = shape(raw)
        sid = source["id"]
        name = sid + label
        last = before.get(sid)
        try:
            state, release, earlier = listed(source, token, abis)
            if state == "unclear":
                raise ValueError("its newest version has several apps and none can be told for a handheld")
            if state == "none":
                raise Passing("no version with an app")
            same_file = last is not None and last["url"] == release["url"] and last["size"] == release["size"] and \
                (release["published_sha256"] is None or release["published_sha256"] == last["sha256"])
            if same_file:
                entry = dict(last)
                entry["earlier"] = merge_earlier(earlier, last.get("earlier"), leave_out=last["sha256"])[:MOST_EARLIER]
                entry["signers"] = source.get("signers", [])
                entry["page"], entry["shown"] = source["page"], source["shown"]
                entries.append(with_first_run(entry, source))
                lines.append((name, entry["version"], "same as before"))
                continue
            with tempfile.TemporaryDirectory() as folder:
                path, sha256 = download(release["url"], release["size"], folder)
                if release["published_sha256"] and release["published_sha256"] != sha256:
                    raise ValueError("its file adds up to %s, not the %s its page says" % (sha256, release["published_sha256"]))
                facts = read_apk(path, aapt2, apksigner)
            if facts["package"] != source["package"]:
                raise ValueError("%s is %s, not %s" % (release["version"], facts["package"], source["package"]))
            if facts["versionCode"] is None:
                raise ValueError("%s says no version code" % release["version"])
            allowed = set(source.get("signers", []))
            if allowed and not allowed.intersection(facts["signedBy"]):
                raise ValueError("%s is signed by %s, not by the key of its makers" % (release["version"], ", ".join(facts["signedBy"]) or "nobody"))
            if last and last.get("versionCode") and facts["versionCode"] < last["versionCode"]:
                raise Passing("%s has version code %d, below the %d of %s" % (release["version"], facts["versionCode"], last["versionCode"], last["version"]))
            earlier = merge_earlier(earlier, [last["sha256"]] if last else [], last.get("earlier") if last else [], leave_out=sha256)
            entry = entry_for(source, release, facts, sha256, earlier)
            entries.append(entry)
            news.append("%s %s" % (name, entry["version"]))
            lines.append((name, entry["version"], "new: code %d" % facts["versionCode"]))
        except Exception as error:  # One source failing leaves the others, and its last good entry, as they are.
            # With no good entry to keep, the emulator is missing from the catalog: that does not wait.
            problems.append({"name": name, "problem": str(error), "passing": last is not None and isinstance(error, PASSING)})
            if last:
                entries.append(last)
            lines.append((name, last["version"] if last else "-", "PROBLEM: %s" % error))
    return entries


def to_tell(problems, known, now):
    """
    What to remember of the problems of this run, by the name of their source, and those to tell now,
    from what was remembered of the run before: see PATIENCE and REMINDER.
    """
    remembered, telling = {}, []
    for problem in problems:
        record = known.get(problem["name"])
        # A place that does not answer says nothing of the problem its file had: that one is still there.
        if record is None or (record["passing"] and not problem["passing"]):
            record = {"since": now.strftime(MOMENT), "passing": problem["passing"], "problem": problem["problem"], "told": None}
        due = not record["passing"] or now - moment(record["since"]) >= PATIENCE
        if due and (record["told"] is None or now - moment(record["told"]) >= REMINDER):
            record = dict(record, told=now.strftime(MOMENT))
            telling.append("%s: %s (since %s)" % (problem["name"], problem["problem"], record["since"]))
        remembered[problem["name"]] = record
    return remembered, telling


def moment(text):
    return datetime.datetime.strptime(text, MOMENT).replace(tzinfo=datetime.timezone.utc)


def commit_message(news, remembered, known):
    """What changed, for the log: new versions, or else the problems that came or went."""
    if news:
        return "Emulator catalog: " + ", ".join(news)
    came = [name for name in remembered if name not in known]
    went = [name for name in known if name not in remembered]
    told = [name for name in remembered if name in known and remembered[name] != known[name]]
    parts = [(what, names) for what, names in (("no good answer for ", came), ("still no good answer for ", told), ("good answer again for ", went)) if names]
    return "Emulator catalog: " + ("; ".join(what + ", ".join(names) for what, names in parts) or "sources")


def main(sources_path, catalog_path, problems_path=None):
    with open(sources_path, encoding="utf-8") as handle:
        sources = json.load(handle)
    before, before_nightly = {}, {}
    if os.path.exists(catalog_path):
        with open(catalog_path, encoding="utf-8") as handle:
            written = json.load(handle)
        before = {e["id"]: e for e in written.get("emulators", [])}
        before_nightly = {e["id"]: e for e in written.get("nightly", [])}
    token = os.environ.get("GITHUB_TOKEN")
    abis = sources["abis"]
    tools = build_tool("aapt2"), build_tool("apksigner")

    problems, news, lines = [], [], []
    emulators = read_all(sources["sources"], before, token, abis, tools, lines, problems, news)
    nightly = read_all(sources.get("nightly", []), before_nightly, token, abis, tools, lines, problems, news, label=" nightly")

    catalog = {
        "schema": 1,
        "about": "Written four times a day by the workflow Emulator catalog from emulators/sources.json: do not edit by hand.",
        "abi": abis[0],
        "emulators": emulators,
        # Apart from the rest: a launcher that does not know of them never takes one for the version to bring.
        "nightly": nightly,
        "recommended": {key: value for key, value in sources.get("recommended", {}).items() if key != "about"},
    }
    with open(catalog_path, "w", encoding="utf-8") as handle:
        json.dump(catalog, handle, indent=2, ensure_ascii=False)
        handle.write("\n")
    known, remembered = {}, {}
    if problems_path:
        if os.path.exists(problems_path):
            with open(problems_path, encoding="utf-8") as handle:
                known = json.load(handle)["problems"]
        remembered, telling = to_tell(problems, known, datetime.datetime.now(datetime.timezone.utc))
        with open(problems_path, "w", encoding="utf-8") as handle:
            json.dump({"about": "Written by the workflow Emulator catalog: the sources that kept their last good version in its last run, "
                                "since when, and when the workflow last failed to tell it. Do not edit by hand.",
                       "problems": remembered}, handle, indent=2, ensure_ascii=False)
            handle.write("\n")
    else:
        telling = ["%s: %s" % (p["name"], p["problem"]) for p in problems if not p["passing"]]
    reports = os.environ.get("CATALOG_REPORTS", ".")
    with open(os.path.join(reports, "problems.txt"), "w", encoding="utf-8") as handle:
        handle.write("".join(line + "\n" for line in telling))
    with open(os.path.join(reports, "commit-message.txt"), "w", encoding="utf-8") as handle:
        handle.write(commit_message(news, remembered, known) + "\n")

    # One notice with every line, and a warning for each problem: the checks of a pull request show them.
    print("::notice title=Emulator catalog::" + "%0A".join("%s %s · %s" % line for line in lines).replace("\n", " "))
    for problem in problems:
        print("::warning title=Emulator catalog::" + ("%s: %s" % (problem["name"], problem["problem"])).replace("\n", " "))
    summary = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary:
        with open(summary, "a", encoding="utf-8") as handle:
            handle.write("| Emulator | Version | |\n|---|---|---|\n")
            for sid, version, what in lines:
                handle.write("| %s | %s | %s |\n" % (sid, version, what.replace("|", "/")))
    print("%d emulators, %d nightly, %d new, %d problems, %d to tell, at %s" % (len(emulators), len(nightly), len(news), len(problems), len(telling),
                                                        datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")))


if __name__ == "__main__":
    if len(sys.argv) not in (3, 4):
        raise SystemExit("usage: emulator_catalog.py sources.json catalog.json [problems.json]")
    main(*sys.argv[1:])
