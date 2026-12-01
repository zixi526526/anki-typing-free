"""Local low-latency mechanical keyboard sound engine for Windows Anki Desktop.

Backend priority:
1. QtMultimedia QSoundEffect pool (polyphonic, native volume, <10ms latency) if bundled.
2. Windows built-in `winsound.PlaySound(..., SND_MEMORY | SND_ASYNC | SND_NODEFAULT)`
   with in-memory PCM volume scaling (zero third-party deps, ~2ms latency, never
   interferes with Anki's mpv card audio player).
3. Linux fallback (`pw-play` / `paplay` / `aplay`) for cross-platform safety.
"""

from __future__ import annotations

import array
import io
import logging
import os
import random
import shutil
import subprocess
import sys
import wave
from typing import Dict, List, Optional

logger = logging.getLogger("anki_typing_free.audio")

_SOUNDS_DIR = os.path.join(os.path.dirname(__file__), "sounds")

_KEY_FILES = ["key_1.wav", "key_2.wav", "key_3.wav", "key_4.wav", "key_5.wav"]
_ALL_FILES = _KEY_FILES + ["space.wav", "backspace.wav", "enter.wav", "success.wav", "error.wav"]


def _scale_wav_bytes(raw_wav: bytes, volume: float) -> bytes:
    """Return a 16-bit PCM WAV byte string scaled by volume in [0.0, 1.0]."""
    vol = max(0.0, min(1.0, float(volume)))
    if vol >= 0.99:
        return raw_wav
    try:
        with wave.open(io.BytesIO(raw_wav), "rb") as wf:
            params = wf.getparams()
            frames = wf.readframes(params.nframes)
        if params.sampwidth != 2:
            return raw_wav
        samples = array.array("h")
        samples.frombytes(frames)
        for i in range(len(samples)):
            val = int(samples[i] * vol)
            if val > 32767:
                val = 32767
            elif val < -32768:
                val = -32768
            samples[i] = val
        out = io.BytesIO()
        with wave.open(out, "wb") as wf_out:
            wf_out.setparams(params)
            wf_out.writeframes(samples.tobytes())
        return out.getvalue()
    except Exception:
        return raw_wav


class SoundEngine:
    """Plays local mechanical keyboard and match/mismatch feedback sounds."""

    def __init__(self, sounds_dir: Optional[str] = None) -> None:
        self._sounds_dir = sounds_dir or _SOUNDS_DIR
        self._enabled: bool = True
        self._key_enabled: bool = True
        self._success_enabled: bool = True
        self._error_enabled: bool = True
        self._volume: float = 0.75
        self._last_key_idx: int = -1

        self._raw_cache: Dict[str, bytes] = {}
        self._scaled_cache: Dict[str, bytes] = {}
        self._scaled_volume: float = -1.0

        # Backend state
        self._backend: str = "none"
        self._qt_pools: Dict[str, List[object]] = {}
        self._qt_pool_cursor: Dict[str, int] = {}
        self._linux_cmd: Optional[str] = None

        self._load_raw_files()
        self._init_backend()

    def _load_raw_files(self) -> None:
        for fname in _ALL_FILES:
            path = os.path.join(self._sounds_dir, fname)
            if os.path.isfile(path):
                try:
                    with open(path, "rb") as f:
                        self._raw_cache[fname] = f.read()
                except OSError:
                    logger.debug("Failed to read sound file: %s", fname)

    def _init_backend(self) -> None:
        # 1. Try QtMultimedia QSoundEffect (best: polyphonic + native volume)
        if self._try_init_qt_multimedia():
            self._backend = "qt_multimedia"
            return

        # 2. Windows built-in winsound (guaranteed available on Windows Python)
        if sys.platform.startswith("win"):
            try:
                import winsound  # noqa: F401
                self._backend = "winsound"
                self._rebuild_scaled_cache()
                return
            except Exception:
                pass

        # 3. Linux lightweight CLI fallback
        for cmd in ("pw-play", "paplay", "aplay"):
            if shutil.which(cmd):
                self._linux_cmd = cmd
                self._backend = "linux_cli"
                return

        self._backend = "none"

    def _try_init_qt_multimedia(self) -> bool:
        try:
            from aqt.qt import QUrl  # type: ignore
            try:
                from PyQt6.QtMultimedia import QSoundEffect  # type: ignore
            except ImportError:
                from PyQt5.QtMultimedia import QSoundEffect  # type: ignore

            # Create a small round-robin pool per sound for polyphony
            for fname in _ALL_FILES:
                path = os.path.join(self._sounds_dir, fname)
                if not os.path.isfile(path):
                    continue
                pool_size = 3 if fname in _KEY_FILES else 2
                pool = []
                for _ in range(pool_size):
                    eff = QSoundEffect()
                    eff.setSource(QUrl.fromLocalFile(path))
                    eff.setVolume(self._volume)
                    pool.append(eff)
                self._qt_pools[fname] = pool
                self._qt_pool_cursor[fname] = 0
            return bool(self._qt_pools)
        except Exception:
            self._qt_pools.clear()
            return False

    def _rebuild_scaled_cache(self) -> None:
        if abs(self._scaled_volume - self._volume) < 0.005 and self._scaled_cache:
            return
        self._scaled_cache = {
            fname: _scale_wav_bytes(raw, self._volume)
            for fname, raw in self._raw_cache.items()
        }
        self._scaled_volume = self._volume

    def configure(
        self,
        *,
        enabled: bool,
        key_enabled: bool,
        success_enabled: bool,
        error_enabled: bool,
        volume: float,
    ) -> None:
        self._enabled = bool(enabled)
        self._key_enabled = bool(key_enabled)
        self._success_enabled = bool(success_enabled)
        self._error_enabled = bool(error_enabled)
        self._volume = max(0.0, min(1.0, float(volume)))

        if self._backend == "qt_multimedia":
            for pool in self._qt_pools.values():
                for eff in pool:
                    try:
                        eff.setVolume(self._volume)
                    except Exception:
                        pass
        elif self._backend == "winsound":
            self._rebuild_scaled_cache()

    @property
    def backend_name(self) -> str:
        return self._backend

    def _play_file(self, fname: str) -> None:
        if not self._enabled or self._volume <= 0.001:
            return
        if self._backend == "qt_multimedia":
            pool = self._qt_pools.get(fname)
            if not pool:
                return
            idx = self._qt_pool_cursor[fname] % len(pool)
            self._qt_pool_cursor[fname] = (idx + 1) % len(pool)
            try:
                eff = pool[idx]
                if eff.isPlaying():
                    eff.stop()
                eff.play()
            except Exception:
                pass
        elif self._backend == "winsound":
            wav_bytes = self._scaled_cache.get(fname)
            if not wav_bytes:
                return
            try:
                import winsound

                winsound.PlaySound(
                    wav_bytes,
                    winsound.SND_MEMORY | winsound.SND_ASYNC | winsound.SND_NODEFAULT,
                )
            except Exception:
                pass
        elif self._backend == "linux_cli" and self._linux_cmd:
            path = os.path.join(self._sounds_dir, fname)
            if not os.path.isfile(path):
                return
            try:
                subprocess.Popen(
                    [self._linux_cmd, path],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                )
            except Exception:
                pass

    def play_key(self) -> None:
        if not self._key_enabled:
            return
        # Pick a random variation avoiding immediate repeat for organic mechanical feel
        candidates = [i for i in range(len(_KEY_FILES)) if i != self._last_key_idx]
        idx = random.choice(candidates) if candidates else 0
        self._last_key_idx = idx
        self._play_file(_KEY_FILES[idx])

    def play_space(self) -> None:
        if not self._key_enabled:
            return
        self._play_file("space.wav")

    def play_backspace(self) -> None:
        if not self._key_enabled:
            return
        self._play_file("backspace.wav")

    def play_enter(self) -> None:
        if not self._key_enabled:
            return
        self._play_file("enter.wav")

    def play_success(self) -> None:
        if not self._success_enabled:
            return
        self._play_file("success.wav")

    def play_error(self) -> None:
        if not self._error_enabled:
            return
        self._play_file("error.wav")
