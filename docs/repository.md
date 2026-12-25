# How this repository works

What the files here are for, and what writes them. If you only want Avalon, the [README](../README.md) is all you need.

## For apps and websites

[`channels/beta.json`](../channels/beta.json) and, from the first stable version, `channels/stable.json` describe the latest version of each channel: number, APK link, size, SHA-256 and release notes in each language. Avalon reads them from `https://raw.githubusercontent.com/adrigm/avalon-releases/main/channels/`. They are written by the release workflow: do not edit them by hand. The notes of a beta, in its file and on its release page, tell only what it adds to the previous beta; those of a stable version tell everything it brings. Each file stays under 200 KiB, as Avalon up to 0.9.0-beta.20 reads no more than 256 KiB of it: when the notes of a version do not fit, the file keeps the newest ones, and the page of the release has them all.

## Announcements on Discord

When a version is published here, the workflow *Announce on Discord* waits for its article on [avalon-launcher.com](https://avalon-launcher.com/news) and posts what it brings in #announcements, on [Avalon's Discord](https://discord.gg/kv6GH8fuFS). The text is `announcements/<tag>.md`, which the release workflow puts here with the version. Without it, the workflow sums up the release notes.

The workflow *Emulator catalog* tells #emulator-updates about each new version of the emulators below, except their nightly builds.

## Emulator catalog

Avalon can install and update some emulators for you, always from the page where their makers publish them. `emulators/catalog.json` tells it, for each one, the newest version, the one file of it for a handheld, and what that file is: its package, its version code, the SHA-256 of the key its makers sign it with, and its own SHA-256. Avalon checks every file it downloads against it, and Android asks you before anything new is installed.

- `emulators/sources.json` is written by hand: where each emulator is published, how to tell its file apart, and its makers' keys. A source is only added after its license, its code and its releases are read.
- `emulators/catalog.json` is written four times a day by the workflow *Emulator catalog*: do not edit it by hand. A new file that does not match its source (another package, another key, a lower version code) is left out and the last good one stays.
- `emulators/problems.json` is written by the same workflow: the sources that kept their last good version in its last run, and since when. The run fails, so someone looks at it, when a file is not what its source says, or when a place has not answered, or has shown an older version, for two days. Each problem is told once, and again a week later if it is still there.
- No emulator, BIOS or firmware is hosted here: the catalog only holds links, sizes and digests.
