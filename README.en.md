# Anki Typing Free

[简体中文](README.md) · **English**

Anki Typing Free adds a typing bar to the bottom of the Anki reviewer. Type any word, phrase, collocation, or example sentence from either side of the current card and press **Enter** to check it. It works with your existing cards and templates, with no target field to configure and no text to select or copy. Each keystroke can play a local mechanical keyboard sound. Submitting an answer gives separate visual and audio feedback.

## Install or uninstall

### Installation (Anki Desktop on Windows)

1. [**Download `anki-typing-free_v1.2.0.ankiaddon`**](https://github.com/zixi526526/anki-typing-free/releases/download/v1.2.0/anki-typing-free_v1.2.0.ankiaddon).
2. Open Anki, choose **Tools → Add-ons → Install from file…**, and select the downloaded `.ankiaddon` file.
3. Restart Anki after installation.

[View the latest release](https://github.com/zixi526526/anki-typing-free/releases/latest)

### Disable or uninstall

Open **Tools → Add-ons**, select **Anki Typing Free (随手打字反馈)**, disable or delete it, and restart Anki. The add-on leaves notes, card content, and the scheduling algorithm intact. Its rating and undo shortcuts use Anki’s own reviewer actions and affect review history and scheduling as usual.

## Keyboard shortcuts

Open the gear icon next to the typing bar or choose **Tools → Typing Free 设置…** to configure typing-mode shortcuts. You can record a new shortcut, clear a binding, or restore the defaults.

### Reviewer shortcuts

| Default shortcut | Action |
| --- | --- |
| `Ctrl+L` | Toggle persistent typing mode. When enabled, it stays active as you move between cards until you press `Ctrl+L` again or press `Esc`. |
| `Ctrl+Shift+T` | Collapse or expand the typing bar. |

### Shortcuts while the input field is focused

| Default shortcut | Action |
| --- | --- |
| `Enter` | Check the current input without revealing the answer or rating the card. |
| `Space` twice on the question side | Show the answer, remove the extra spaces, and keep the typing field focused. |
| `Space` twice on the answer side | Rate **Good** by default. Change this to Easy, Hard, Again, or no action in the shortcut settings. |
| `Alt+Q` | Rate **Easy** after revealing the answer. |
| `Alt+W` | Rate **Good** after revealing the answer. |
| `Alt+E` | Rate **Hard** after revealing the answer. |
| `Alt+R` | Rate **Again** after revealing the answer. |
| `Alt+A` | Replay audio for the current card. |
| `Alt+Z` | Undo the last rating. |
| `Alt+S` | Mute or unmute the local keyboard sounds. |
| `Ctrl+U` | Clear the input field. |
| `Esc` | Exit typing mode and return focus to the Anki reviewer. |

## Matching and privacy

- The add-on checks visible text from either side of the card, including the back before you reveal it. Checking your input keeps the card on its current side and leaves the answer text hidden.
- Matching is case-insensitive by default and normalizes whitespace and quotation marks. Inline formatting preserves words, separate text regions stay separate, and CSS, JavaScript, attributes, hidden elements, and `[sound:...]` markers are excluded.
- If the original text does not match, the add-on checks English inflections across whole words within the same text region. For example, `important limitation` matches `important limitations`. This setting is on by default and supports plurals, verb forms, comparatives, and possessives.
- The add-on runs locally with bundled WAV files. It makes no network requests, uses no system-wide keyboard listener, and does not persist the text you type.

## Development and tests

Run `python -m unittest discover -s tests -v` from the repository root. The tests use synthetic examples and require no personal decks.

Run `python build_addon.py` to build the installer.

## License

[MIT](LICENSE).
