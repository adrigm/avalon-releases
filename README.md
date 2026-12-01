# Avalon · releases

**Avalon** is a frontend (launcher) for modern Android handhelds, made for the dual-screen AYN Thor and also for single-screen consoles. It needs Android 13 or later.

This repository only holds the published versions. The code is not public.

## Download

- **Stable**: the [latest release](https://github.com/adrigm/avalon-releases/releases/latest).
- **Beta**: the ones marked *Pre-release* in [Releases](https://github.com/adrigm/avalon-releases/releases). They bring what is new sooner, and maybe a bug or two.

Download the `.apk` on the console and install it. Once installed, Avalon updates itself: it checks for new versions when it starts and once a day, tells you what they bring and installs them. Choose the channel in **Settings › System › Updates**. The first time, Android asks you to let Avalon install apps; from then on it can update without asking.

## Check that an APK is genuine

Every version is signed with the same key. SHA-256 fingerprint of the signing certificate:

```
98:22:F4:37:03:1B:23:51:59:5E:05:6B:D3:1F:2B:EA:9A:A6:44:B5:32:97:7E:3B:CC:DC:BA:2F:CD:42:86:3F
```

With the Android build tools: `apksigner verify --print-certs avalon-X.apk`. Each release also gives the SHA-256 of its APK.

## For apps and websites

`channels/stable.json` and `channels/beta.json` describe the latest version of each channel: number, APK link, size, SHA-256 and release notes in each language. Avalon reads them from `https://raw.githubusercontent.com/adrigm/avalon-releases/main/channels/`. They are written by the release workflow: do not edit them by hand.
