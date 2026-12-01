# Avalon · versiones

**Avalon** es un frontend (launcher) para consolas Android modernas, pensado para la AYN Thor con sus dos pantallas y también para consolas de una sola pantalla. Requiere Android 13 o superior.

Este repositorio solo guarda las versiones publicadas. El código no es público.

## Descargar

- **Estable**: la [última versión](https://github.com/adrigm/avalon-releases/releases/latest).
- **Beta**: las marcadas como *Pre-release* en [Releases](https://github.com/adrigm/avalon-releases/releases). Traen lo nuevo antes y quizá algún fallo.

Descarga el `.apk` en la consola e instálalo. Una vez instalado, Avalon se actualiza solo: busca versiones nuevas al arrancar y una vez al día, te cuenta lo que traen e instala la nueva. El canal se elige en **Ajustes › Sistema › Actualizaciones**. La primera vez, Android te pedirá que permitas a Avalon instalar apps; a partir de ahí se actualiza sin preguntar.

## Comprobar que un APK es auténtico

Todas las versiones van firmadas con la misma clave. Huella SHA-256 del certificado:

```
98:22:F4:37:03:1B:23:51:59:5E:05:6B:D3:1F:2B:EA:9A:A6:44:B5:32:97:7E:3B:CC:DC:BA:2F:CD:42:86:3F
```

Con las herramientas de Android: `apksigner verify --print-certs avalon-X.apk`. Cada versión dice también el SHA-256 de su APK.

## Para quien hace una app o una web

`channels/stable.json` y `channels/beta.json` describen la última versión de cada canal (número, enlace del APK, tamaño, SHA-256 y novedades por idioma). Avalon los lee desde `https://raw.githubusercontent.com/adrigm/avalon-releases/main/channels/`. Los escribe el flujo de publicación: no los edites a mano.

---

# Avalon · releases

**Avalon** is a frontend (launcher) for modern Android handhelds, made for the dual-screen AYN Thor and also for single-screen consoles. It needs Android 13 or later. This repository only holds the published versions; the code is not public.

- **Stable**: the [latest release](https://github.com/adrigm/avalon-releases/releases/latest). **Beta**: the *Pre-release* ones.
- Once installed, Avalon updates itself: it checks when it starts and once a day, tells you what is new and installs it. Choose the channel in **Settings › System › Updates**.
- Signing certificate SHA-256: `98:22:F4:37:03:1B:23:51:59:5E:05:6B:D3:1F:2B:EA:9A:A6:44:B5:32:97:7E:3B:CC:DC:BA:2F:CD:42:86:3F`.
