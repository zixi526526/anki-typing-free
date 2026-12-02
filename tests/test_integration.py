"""Integration & packaging verification tests for Anki Typing Free."""

import json
import os
import py_compile
import sys
import unittest
import wave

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
        self.assertEqual(manifest["version"], "1.1.1")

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
        for p in py_files:
            py_compile.compile(p, doraise=True)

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
