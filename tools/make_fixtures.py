"""Deterministic fixture libraries for the test suite.

/tmp gets wiped between sessions, so the tests call ``build_all()`` at start.
WAV files (with RIFF INFO tags) are generated in pure Python; when ffmpeg is
available we additionally produce real MP3/FLAC/OPUS files so the other tag
readers get exercised too. Some of those files also get a tiny embedded cover
picture (ID3 APIC / Vorbis metadata_block_picture) so embedded-art extraction
has something to find.
"""
import base64
import math
import os
import shutil
import struct
import subprocess
import zlib

TESTLIB = "/tmp/opencode/testlib"
TESTMUSIC = "/tmp/opencode/testmusic"


def _ffmpeg_available() -> bool:
    return shutil.which("ffmpeg") is not None


def make_wav(path, title="", artist="", ms=4000, sr=8000, freq=440.0):
    """Pure-Python 16-bit mono WAV with an INFO chunk (INAM/IART tags)."""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    n = int(sr * ms / 1000)
    data = b"".join(
        struct.pack("<h", int(12000 * math.sin(2 * math.pi * freq * i / sr)))
        for i in range(n)
    )

    def info_sub(name, value):
        raw = value.encode("utf-8")
        if len(raw) % 2:
            raw += b"\x00"
        return name.encode() + struct.pack("<I", len(raw)) + raw

    info = b""
    if title:
        info += info_sub("INAM", title)
    if artist:
        info += info_sub("IART", artist)

    fmt = struct.pack("<HHIIHH", 1, 1, sr, sr * 2, 2, 16)
    chunks = b"fmt " + struct.pack("<I", len(fmt)) + fmt
    if info:
        chunks += b"INFO" + struct.pack("<I", len(info)) + info
    chunks += b"data" + struct.pack("<I", len(data)) + data
    with open(path, "wb") as f:
        f.write(b"RIFF" + struct.pack("<I", 4 + len(chunks)) + b"WAVE" + chunks)


def _transcode(src, dst, codec_args):
    """ffmpeg-encode src -> dst; returns True on success."""
    if not _ffmpeg_available():
        return False
    try:
        subprocess.run(
            ["ffmpeg", "-y", "-loglevel", "error", "-i", src]
            + codec_args
            + [dst],
            check=True,
            timeout=120,
        )
        os.remove(src)
        return True
    except Exception:
        return False


def tiny_png(path: str, rgb=(214, 96, 60), size: int = 32) -> bytes:
    """Write a tiny solid-colour PNG (pure Python) and return its bytes."""
    def chunk(typ: bytes, data: bytes) -> bytes:
        body = typ + data
        return struct.pack(">I", len(data)) + body + struct.pack(">I", zlib.crc32(body))

    raw = b"".join(b"\x00" + bytes(list(rgb) * size) for _ in range(size))
    png = (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", struct.pack(">IIBBBBB", size, size, 8, 2, 0, 0, 0))
        + chunk(b"IDAT", zlib.compress(raw, 9))
        + chunk(b"IEND", b"")
    )
    with open(path, "wb") as fh:
        fh.write(png)
    return png


def embed_cover(path: str, art: bytes) -> bool:
    """Embed a cover picture into an existing audio file via mutagen."""
    try:
        import mutagen

        audio = mutagen.File(path)
        if audio is None:
            return False
        if audio.tags is None:
            try:
                from mutagen.id3 import ID3

                audio.add_tags()
            except Exception:
                return False
        name = os.path.splitext(path)[1].lower()
        if name == ".mp3":
            from mutagen.id3 import APIC

            audio.tags.add(
                APIC(encoding=3, mime="image/png", type=3, desc="cover", data=art)
            )
            audio.save()
            return True
        # FLAC / OGG / OPUS: base64-encoded FLAC picture block
        import mutagen.flac

        pic = mutagen.flac.Picture()
        pic.data = art
        pic.type = 3
        pic.mime = "image/png"
        pic.desc = "cover"
        pic.width = 32
        pic.height = 32
        pic.depth = 24
        audio.tags["metadata_block_picture"] = [
            base64.b64encode(pic.write()).decode("ascii")
        ]
        audio.save()
        return True
    except Exception:
        return False


def _meta(title, artist):
    out = []
    if title:
        out += ["-metadata", f"title={title}"]
    if artist:
        out += ["-metadata", f"artist={artist}"]
    return out


def _tagged(path, title, artist, fmt="wav", **kw):
    """Create an audio file in the requested format (falls back to WAV)."""
    tmp = path + ".tmpsrc.wav"
    make_wav(tmp, title, artist, **kw)
    ok = False
    if fmt == "mp3":
        ok = _transcode(tmp, path, ["-codec:a", "libmp3lame", "-qscale:a", "4"] + _meta(title, artist))
    elif fmt == "flac":
        ok = _transcode(tmp, path, ["-codec:a", "flac"] + _meta(title, artist))
    elif fmt == "opus":
        ok = _transcode(tmp, path, ["-codec:a", "libopus"] + _meta(title, artist))
    if not ok:
        os.replace(tmp, path)
    else:
        try:
            os.remove(tmp)
        except OSError:
            pass


def build_testlib():
    """Nested fixture: alpha/albumA (2), alpha/albumB (1), beta/singles (1), flat (3)."""
    shutil.rmtree(TESTLIB, ignore_errors=True)
    ff = _ffmpeg_available()
    _tagged(f"{TESTLIB}/alpha/albumA/track1.mp3" if ff else f"{TESTLIB}/alpha/albumA/track1.wav",
            "track1", "Album A", "mp3" if ff else "wav")
    _tagged(f"{TESTLIB}/alpha/albumA/track2.mp3" if ff else f"{TESTLIB}/alpha/albumA/track2.wav",
            "track2", "", "mp3" if ff else "wav")
    _tagged(f"{TESTLIB}/alpha/albumB/ballad.mp3" if ff else f"{TESTLIB}/alpha/albumB/ballad.wav",
            "ballad", "Deep Cuts", "mp3" if ff else "wav")
    _tagged(f"{TESTLIB}/beta/singles/single.flac" if ff else f"{TESTLIB}/beta/singles/single.wav",
            "single", "Singles", "flac" if ff else "wav")
    _tagged(f"{TESTLIB}/flat/flac_track.flac" if ff else f"{TESTLIB}/flat/flac_track.wav",
            "flac_track", "Flat", "flac" if ff else "wav")
    _tagged(f"{TESTLIB}/flat/opus_track.opus" if ff else f"{TESTLIB}/flat/opus_track.wav",
            "opus_track", "Flat", "opus" if ff else "wav")
    make_wav(f"{TESTLIB}/flat/wave.wav", "wave", "", ms=4000)
    if ff:
        # embed a tiny cover picture into a few files (MP3 ID3 APIC +
        # FLAC/OPUS metadata_block_picture); WAV stays art-free on purpose
        art = tiny_png("/tmp/opencode/_fixture_cover.png", (214, 96, 60))
        for p in (f"{TESTLIB}/alpha/albumA/track1.mp3",
                  f"{TESTLIB}/beta/singles/single.flac",
                  f"{TESTLIB}/flat/flac_track.flac",
                  f"{TESTLIB}/flat/opus_track.opus"):
            embed_cover(p, art)


def build_testmusic():
    """Smoke-test fixture: a couple of tracks incl. a nested folder."""
    shutil.rmtree(TESTMUSIC, ignore_errors=True)
    ff = _ffmpeg_available()
    make_wav(f"{TESTMUSIC}/a_wav.wav", "", "", ms=4000)
    _tagged(f"{TESTMUSIC}/sub/nested.mp3" if ff else f"{TESTMUSIC}/sub/nested.wav",
            "Sub Folder Tune", "Deep Cuts", "mp3" if ff else "wav", ms=4049)
    make_wav(f"{TESTMUSIC}/flat_extra.wav", "Extra Flat", "Someone", ms=2000)


def build_all():
    build_testlib()
    build_testmusic()


if __name__ == "__main__":
    build_all()
    print("fixtures built:", TESTLIB, TESTMUSIC)
