<div align="center">

# PMMP — PM-Music-Player

**A modern, directory-based music player for Linux.**
No albums, no databases — point it at your music folders and listen.

![PMMP main window](docs/screenshot.png)

`MP3` · `FLAC` · `WAV` · `OGG` · `OPUS` — AppImage · `.deb` · `.rpm` (x86_64)

</div>

> ## ⚠️ Written by an AI — use with caution
>
> **This entire project was written by an AI coding assistant** (code, packaging,
> tests and documentation). It was built and tested against a synthetic fixture
> library, but **it may contain bugs**
>
> - **Use with caution.** Keep backups of your music before using destructive
>   features such as *Delete from Disk*.
> - Bugs, crashes and missing features: please open an issue — expectations are
>   managed accordingly.
> - No warranty, express or implied. See the [LICENSE](LICENSE) for details.

---

## Why PMMP?

Most players want you to import, tag and organise your music first. PMMP does
the opposite: **your folder structure is the library.** Add a folder, and every
audio file under it (recursively) appears in the table, grouped by folder with
accent-coloured headers. Tags are read when present (title / artist / album)
but never required — untagged files fall back to their filename, and tracks
without an album tag collect under *No Album*.

## Features

### Library & browsing
- **Directory-first library** — add any folders (button, `Ctrl+O`, or drag &
  drop); scanned recursively in the background with live progress.
- **Folder grouping** — tracks grouped by containing folder with separator
  headers; the sidebar tree mirrors the folder hierarchy and clicking a folder
  filters the table to it (click again to clear).
- **Album view** — settings switches the sidebar to a flat album list built
  from album tags.
- **Live search** across title / artist / path; sortable columns (sorting keeps
  folder grouping intact); overlapping sources are deduplicated by path.

### Playback
- **Play queue sidebar** — the currently playing song is always the first row;
  songs you already passed disappear as they play. Shuffle shows the shuffled
  up-next order. *Previous* always returns to the track that was actually
  playing before, even in shuffle mode (playback history).
- **Smart auto-queue** — manual adds ("Add to Queue as Next" / "at End") only
  ever contain what you added. When the queue runs out with Repeat-All on, a
  fresh queue is generated from **what is on screen** (selected folder / album /
  playlist / search, or the whole library when nothing is filtered) and marked
  with a "— new queue —" separator.
- **Waveform seek bar** — click or drag anywhere on the loudness envelope to
  seek; the envelope is computed with ffmpeg (if installed) and cached on disk.
  Without ffmpeg the seek bar degrades gracefully to a plain groove.
- Shuffle, three-state repeat (off / all / one), volume + mute, click-to-set
  volume, now-playing row highlight with accent bar.

### Playlists
- **Virtual playlists** — adding a song never moves the file. Each entry is
  stored as metadata (title / artist / album / duration), so a playlist re-finds
  its songs automatically even after the files move to another folder; deleted
  files simply drop out of the count.
- Opening a playlist shows a **header banner**: picture, big name, track count
  and a *Back to library* button. Add tracks via the per-row ⋮ block or the
  table context menu; remove them with *Remove from Playlist '<name>'*.

### Look & feel
- **Five themes** (Midnight default, Violet, Forest, Sunset, Light) plus a
  custom accent-colour picker; the choice is remembered.
- **Real embedded album art** (ID3 APIC, FLAC/OGG/OPUS picture blocks, MP4
  covr) in the player bar, playlist banner and album view — with a settings
  toggle back to generated gradient tiles.
- **Subtle animations** — short eased fade/slide entrances (boot, banner, tabs,
  sidebars, queue, track change); exits stay instant. One settings switch turns
  all of it off.
- Custom-painted vector icons (no icon theme needed), hover/selection states,
  adjustable layout (draggable splitters, hideable sidebars), remembered
  geometry.

### Per-row actions (⋮)
Every song row has a three-dot button at its right edge: **Add to Queue as
Next**, **Add to Queue at End**, **Add to Playlist** (submenu + "New
playlist…"), **Delete from Disk** (asks for confirmation first, then removes the
file and syncs library, queue and playlists). With several rows selected, the
block acts on the whole selection. The right-click context menu offers the same
actions.

## Installation

Pre-built x86_64 packages are attached to every release:

| Package | Install |
|---|---|
| **AppImage** | `chmod +x PMMP-1.0.0-x86_64.AppImage && ./PMMP-1.0.0-x86_64.AppImage` (add `--appimage-extract-and-run` on systems without FUSE) |
| **.deb** (Debian/Ubuntu) | `sudo apt install ./pmmp_1.0.0_amd64.deb` |
| **.rpm** (Fedora/RHEL/openSUSE) | `sudo dnf install pmmp-1.0.0-1.x86_64.rpm` |

All packages bundle their own Python + Qt runtime — the target machine needs a
working desktop stack (X11/Wayland, libxcb, EGL, PulseAudio/PipeWire/ALSA) but
**not** Python or PySide6. Install `ffmpeg` on the system to get waveform seek
bars (PMMP does not bundle it: it would add ~650 MB).

### From source

```sh
git clone https://github.com/pmcc727/PM-Music-Player && cd PM-Music-Player
./run.sh        # creates .venv on first run, installs deps, launches
```

Requirements: Python ≥ 3.10 (developed on 3.13), `PySide6 ≥ 6.6`, `mutagen ≥ 1.47`.

## Keyboard shortcuts

| Keys | Action |
|---|---|
| `Space` | Play / pause |
| `Ctrl+O` | Add directory |
| `Ctrl+F` | Focus search |
| `Ctrl+M` | Mute |
| `Ctrl+B` / `Ctrl+Q` | Toggle library / queue sidebar |
| `Del` | Remove selected queue entries |
| `Esc` | Clear search |

## Building the packages

```sh
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
packaging/build_appimage.sh     # needs appimagetool (fetched automatically)
packaging/build_deb.sh          # needs dpkg-deb   (Debian/Ubuntu)
packaging/build_rpm.sh          # needs rpm-build  (Fedora/RHEL)
```

`build_appimage.sh` produces `dist/PMMP.AppDir` (bundled Python + stdlib +
PySide6 + mutagen, pruned of unused Qt modules) and the AppImage; the `.deb`
and `.rpm` scripts reuse that same bundle. Build on a host whose glibc is no
newer than the oldest system you target. If `/tmp` is a small tmpfs, point
`TMPDIR` at a larger filesystem (`TMPDIR=/path/to/bigdir packaging/build_appimage.sh`).

## Project layout

```
pmmp/
  __main__.py   entry point (also: --screenshot self-test hook)
  window.py      main window, player wiring, drag & drop, settings, themes
  model.py       grouped track-table model (folder separators, filtering)
  scanner.py     directory scanning + tag reading (mutagen) + embedded art
  widgets.py     album art, icon buttons, waveform seek bar, queue delegate
  icons.py       QPainter-drawn vector icons (no icon theme needed)
  style.py       theme engine (palette presets + custom accent -> QSS)
  anim.py        subtle entrance animations (global kill-switch)
  peaks.py       ffmpeg loudness-envelope extraction + on-disk cache
  playlists.py   JSON-backed virtual playlists (metadata-matched)
tools/           test suites (queue, features, animations, playlists, …)
packaging/       build_appimage.sh, build_deb.sh, build_rpm.sh
docs/            README screenshots
```

## License

See [LICENSE](LICENSE). Remember the warning at the top: AI-written
software, provided as-is.
