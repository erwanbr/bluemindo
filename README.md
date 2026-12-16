![Bluemindo logo](data/icons/hicolor/128x128/apps/fr.erwanbriand.Bluemindo.png)

# Bluemindo

**Ergonomic music player designed for audiophiles.**

Your music library as a wall of albums, played gapless and at the right loudness.


The library is the interface.
Just as in your living room, in front of your turntable and discs.

[![License: GPL v3+](https://img.shields.io/badge/license-GPL--3.0--or--later-blue.svg)](COPYING)
![GTK 4](https://img.shields.io/badge/GTK-4%20%2B%20libadwaita-4a86cf.svg)
![Python 3](https://img.shields.io/badge/python-3-3776ab.svg)

[Features](#-features) ·
[Installation](#-installation) ·
[Usage](#-usage) ·
[Credits](#-credits)

---

## ✨ Features

### 💿 Your library, album by album
- A wall of album covers, searchable and filterable by **genre, year and artist**
- Sort the wall by **recently added** to show the newest albums first
- **Type anywhere** to search, and play a song straight from the autocompletion
- Artist pages with their picture and **similar artists**

### 🎧 Playback for audiophiles
- **Gapless** playback with GStreamer's playbin3
- **ReplayGain** in album or track mode, measured by Bluemindo itself and applied live, without clipping
- Playlists, automatic playlists based on your listening habits, saved playlists and **m3u / m3u8 import**

### 🎤 Synced lyrics
- Lyrics from [LRCLIB](https://lrclib.net), no account needed
- With synced lyrics, the line being sung is **highlighted and followed**; click a line to jump to it

### 📊 Listening history & Year in Review
- Every song you listen to is recorded (a play counts after 30 seconds, or half of a short song)
- A **Year in Review**: listening time, top artists, albums, songs and genres with their covers, and your listening month by month

### 🖼️ Covers and artist pictures
- Covers, artist pictures and similar artists from **Deezer**, with the **Cover Art Archive** as a fallback
- No API key, no account

### 🖥️ A good GNOME citizen
- Native **GTK 4 and libadwaita** interface
- Full **MPRIS** support: control Bluemindo from your desktop, media keys or any MPRIS client
- Command line remote control

## 📦 Installation

Bluemindo is built with [Meson](https://mesonbuild.com). It needs Python 3, GTK 4.10+, libadwaita 1.6+, PyGObject, GStreamer 1.x, Mutagen and blueprint-compiler.

On Debian:

```sh
sudo apt install python3-gi gir1.2-gtk-4.0 gir1.2-adw-1 gir1.2-gst-plugins-base-1.0 \
    python3-mutagen blueprint-compiler meson gettext \
    gstreamer1.0-plugins-good desktop-file-utils appstream
```

Build and run from the source tree:

```sh
meson setup _build --prefix=$PWD/_build/install
ninja -C _build install
_build/install/bin/bluemindo
```

Or build the **Flatpak** (needs `org.gnome.Sdk//51`):

```sh
flatpak-builder --user --install --force-clean _flatpak \
    build-aux/flatpak/fr.erwanbriand.Bluemindo.json
flatpak run fr.erwanbriand.Bluemindo
```

All the details, including a system-wide install, are in [INSTALL](INSTALL).

## 🎮 Usage

### Keyboard shortcuts

| Shortcut | Action |
| --- | --- |
| *Type anything* | Search the library |
| `Ctrl+F5` | Rescan the library |
| `Ctrl+,` | Preferences |
| `Ctrl+Q` | Quit |

### Command line

A running Bluemindo can be controlled from a terminal:

| Option | Action |
| --- | --- |
| `--playpause` | Play or pause |
| `--stop` | Stop playback |
| `--previous` / `--next` | Jump to the previous / next song |
| `--current` | Show the artist, title and album of the current song |
| `--current-cover` | Show the path to the cover of the current song |
| `--current-lyrics` | Show the lyrics of the current song |
| `--quit` | Quit Bluemindo |

> [!NOTE]
> Nothing is ever written in the music folder: the files are only read. 

## 📜 Credits

Bluemindo is written by Erwan Briand (see [AUTHORS](AUTHORS)); the contributors are listed in [THANKS](THANKS), and the release notes in [CHANGELOG](CHANGELOG).

Bluemindo is free software, released under the [GNU General Public License v3 or later](COPYING).
