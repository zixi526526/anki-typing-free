"""Integration & packaging verification tests for Anki Typing Free."""

import json
import os
import py_compile
import shutil
import subprocess
import sys
import tempfile
import unittest
import wave
from pathlib import Path
from zipfile import ZipFile

ADDON_DIR = os.path.abspath(
    os.path.join(os.path.dirname(__file__), "..", "anki_typing_free")
)
INTERMEDIATE_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if INTERMEDIATE_DIR not in sys.path:
    sys.path.insert(0, INTERMEDIATE_DIR)

from anki_typing_free.audio.sound_engine import SoundEngine, _scale_wav_bytes
from anki_typing_free.config_manager import AddonConfig
from anki_typing_free.core import CardTextIndex, MatchStatus, match_input


class TestAddonAssetsAndConfig(unittest.TestCase):
    def test_manifest_and_config_json_valid(self):
        with open(os.path.join(ADDON_DIR, "manifest.json"), encoding="utf-8") as f:
            manifest = json.load(f)
        self.assertEqual(manifest["package"], "anki_typing_free")
        self.assertEqual(manifest["version"], "1.2.0")

        with open(os.path.join(ADDON_DIR, "config.json"), encoding="utf-8") as f:
            raw_cfg = json.load(f)
        cfg = AddonConfig.from_dict(raw_cfg)
        self.assertEqual(cfg.toggle_input_mode_shortcut, "Ctrl+L")
        self.assertTrue(cfg.double_space_flip)
        self.assertEqual(cfg.double_space_answer_action, "good")
        self.assertEqual(cfg.shortcut_easy, "Alt+Q")
        self.assertEqual(cfg.shortcut_good, "Alt+W")
        self.assertEqual(cfg.shortcut_hard, "Alt+E")
        self.assertEqual(cfg.shortcut_again, "Alt+R")
        self.assertEqual(cfg.shortcut_replay_audio, "Alt+A")
        self.assertEqual(cfg.shortcut_undo, "Alt+Z")
        self.assertEqual(cfg.shortcut_toggle_mute, "Alt+S")
        self.assertEqual(cfg.shortcut_clear_input, "Ctrl+U")
        self.assertIs(raw_cfg["match_inflections"], True)
        self.assertTrue(cfg.to_matcher_config().match_inflections)
        self.assertTrue(AddonConfig.from_dict({}).match_inflections)
        disabled = AddonConfig.from_dict({"match_inflections": False})
        self.assertFalse(disabled.to_matcher_config().match_inflections)
        self.assertIs(disabled.to_dict()["match_inflections"], False)

        # Invalid double_space_answer_action falls back safely to 'good'
        bad_cfg = AddonConfig.from_dict({"double_space_answer_action": "invalid_val"})
        self.assertEqual(bad_cfg.double_space_answer_action, "good")

        # Empty optional shortcut is allowed (disables that individual shortcut)
        cleared_cfg = AddonConfig.from_dict({"shortcut_undo": ""})
        self.assertEqual(cleared_cfg.shortcut_undo, "")

    def test_all_python_files_compile_cleanly(self):
        py_files = []
        for root, _, files in os.walk(ADDON_DIR):
            for fname in files:
                if fname.endswith(".py"):
                    py_files.append(os.path.join(root, fname))
        self.assertGreaterEqual(len(py_files), 10)
        with tempfile.TemporaryDirectory() as tmp:
            for i, path in enumerate(py_files):
                py_compile.compile(path, cfile=os.path.join(tmp, f"{i}.pyc"), doraise=True)

    def test_bundled_lexicon_loads_lazily_and_quickly(self):
        # A fresh interpreter ensures these checks run before any lookup.
        script = """
from time import perf_counter

from anki_typing_free.core import CardTextIndex, MatcherConfig, MatchStatus, inflection, match_input

assert inflection._LEMMA_MAP is None
result = match_input("sample text", CardTextIndex(1, ["sample text"]))
assert result.status == MatchStatus.MATCHED
assert not result.matched_via_inflection

index = CardTextIndex(1, ["boxes"])
assert match_input("box", index, MatcherConfig(
    match_inflections=False, strict_whole_word=True
)).status == MatchStatus.UNMATCHED
assert match_input("猫", index).status == MatchStatus.UNMATCHED
assert inflection._LEMMA_MAP is None

start = perf_counter()
assert inflection.get_lemmas("leaves") == frozenset({"leaves", "leaf", "leave"})
print(perf_counter() - start)
assert len(inflection._LEMMA_MAP) > 50_000
assert "leaf" in inflection._KNOWN_WORDS
"""
        result = subprocess.run(
            [sys.executable, "-c", script],
            cwd=INTERMEDIATE_DIR,
            capture_output=True,
            text=True,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertLess(float(result.stdout.splitlines()[-1]), 2.0)

    def test_build_addon_packages_lexicon_and_license(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / "anki_typing_free"
            shutil.copytree(ADDON_DIR, source, ignore=shutil.ignore_patterns("__pycache__"))
            builder = shutil.copy2(Path(INTERMEDIATE_DIR) / "build_addon.py", root)
            subprocess.run([sys.executable, builder], cwd=root, check=True, capture_output=True)

            output = root / "anki_typing_free_v1.2.0.ankiaddon"
            with ZipFile(output) as archive:
                for name in ("core/data/lemma_lu.csv.gz", "THIRD_PARTY_LICENSES.md"):
                    self.assertEqual(archive.read(name), (source / name).read_bytes())
                self.assertIn(b"Copyright (C) 2019 Brad Jascob", archive.read("THIRD_PARTY_LICENSES.md"))

    def test_mechanical_wav_assets_and_volume_scaling(self):
        sounds_dir = os.path.join(ADDON_DIR, "audio", "sounds")
        expected = [
            "key_1.wav",
            "key_2.wav",
            "key_3.wav",
            "key_4.wav",
            "key_5.wav",
            "space.wav",
            "backspace.wav",
            "enter.wav",
            "success.wav",
            "error.wav",
        ]
        for fname in expected:
            path = os.path.join(sounds_dir, fname)
            self.assertTrue(os.path.isfile(path), f"Missing {fname}")
            with wave.open(path, "rb") as wf:
                self.assertEqual(wf.getnchannels(), 1)
                self.assertEqual(wf.getsampwidth(), 2)
                self.assertEqual(wf.getframerate(), 44100)
                self.assertGreater(wf.getnframes(), 500)

        engine = SoundEngine(sounds_dir)
        self.assertEqual(len(engine._raw_cache), len(expected))
        scaled = _scale_wav_bytes(engine._raw_cache["key_1.wav"], 0.5)
        self.assertGreater(len(scaled), 100)

    def test_rating_ease_mapping_logic(self):
        def resolve(rating_name: str, button_count: int):
            if button_count >= 4:
                return {"again": 1, "hard": 2, "good": 3, "easy": 4}.get(rating_name)
            if button_count == 3:
                return {"again": 1, "hard": 2, "good": 2, "easy": 3}.get(rating_name)
            if button_count == 2:
                return {"again": 1, "hard": 1, "good": 2, "easy": 2}.get(rating_name)
            return None

        self.assertEqual(resolve("easy", 4), 4)
        self.assertEqual(resolve("good", 4), 3)
        self.assertEqual(resolve("hard", 4), 2)
        self.assertEqual(resolve("again", 4), 1)
        self.assertEqual(resolve("easy", 3), 3)
        self.assertEqual(resolve("good", 3), 2)
        self.assertEqual(resolve("again", 3), 1)

    def test_synthetic_notes_extraction(self):
        # Generated notes exercise the field separator and matching without private decks.
        for i in range(50):
            fields = ["", "", "", f"sample phrase {i}", f"example definition {i}"]
            parts = "\x1f".join(fields).split("\x1f")
            idx = CardTextIndex.from_html(i, f"<div>{parts[3]}</div>", "<br>".join(parts[4:]))
            self.assertTrue(idx.available)
            self.assertEqual(match_input(parts[3], idx).status, MatchStatus.MATCHED)
            self.assertEqual(match_input(parts[4], idx).status, MatchStatus.MATCHED)


if __name__ == "__main__":
    unittest.main(verbosity=2)
