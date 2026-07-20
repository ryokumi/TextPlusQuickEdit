# TextPlusQuickEdit

**Edit every Text+ title in your DaVinci Resolve timeline from one list — find, replace, and save them all at once.**

Stop opening each Text+ in the Inspector one by one. TextPlusQuickEdit gathers
all the Text+ titles in your current timeline into a single scrollable list so
you can read, edit, find-and-replace, and save them together.

Works with the **free version** of DaVinci Resolve. No extra libraries to install.

![TextPlusQuickEdit screenshot](screenshot.png)

[![Support me on Ko-fi](https://ko-fi.com/img/githubbutton_sm.svg)](https://ko-fi.com/ryokumi)

> This tool is **free**. If it saves you time, a coffee is always appreciated — but never required. ☕

---

## Features

- **Edit all Text+ in one place** — every Text+ in the timeline, listed together.
- **Find & Replace across the whole timeline** — fix a recurring typo or term in one click. Leave the "Replace with" box empty to delete the matched text.
- **Multi-track view** — titles from V1, V2, V3… are merged into one chronological list, each tagged with its track.
- **Choose which tracks to load** when you start, and reselect any time.
- **Keyboard navigation** — Up/Down (and Tab) jump to the next/previous title.
- **Play/Pause from the tool** — press `F5` to toggle Resolve playback (Windows only).
- **Delete unwanted titles** — each row has a **✕ Delete** button that removes that Text+ clip from the timeline, and **Delete empty Text+** sweeps away every clip whose text is blank (handy after deleting lines with Find & Replace). Other clips are never moved — a gap is simply left behind.
- **Non-destructive** — colors, fonts, position and size are never touched. Only the text changes, and nothing is written back until you click **Save All**.

## Requirements

- DaVinci Resolve (free or Studio), version 17 or newer recommended.
- Python 3 installed on your system (required for Resolve's Python scripting).
  `tkinter` ships with standard Python, so no extra install is needed.

## Installation

1. Download **`TextPlusQuickEdit.py`**.
2. Copy it into your Resolve **Comp scripts** folder:

   **Windows** (no admin rights needed):
   ```
   %APPDATA%\Blackmagic Design\DaVinci Resolve\Support\Fusion\Scripts\Comp
   ```

   **macOS**:
   ```
   ~/Library/Application Support/Blackmagic Design/DaVinci Resolve/Fusion/Scripts/Comp
   ```

   **Linux**:
   ```
   ~/.local/share/DaVinciResolve/Fusion/Scripts/Comp
   ```

   *(If the `Comp` folder doesn't exist, create it.)*

3. Restart DaVinci Resolve.

## How to use

1. Open the timeline you want to edit.
2. Go to the menu **Workspace → Scripts → TextPlusQuickEdit**.
3. Choose which tracks to load, then edit the text in the list.
4. Use **Find & Replace** for bulk changes if needed.
5. Click **Save All** to write your changes back to the timeline.

## Notes

- The `F5` play/pause feature is currently **Windows only** (macOS support is planned for a future update). All editing features work on every platform.
- Always keep a backup / use Resolve's undo (`Ctrl/Cmd+Z`) — this tool changes title text in your project.
- The **✕ Delete** and **Delete empty Text+** buttons remove clips from the timeline. A confirmation dialog is shown first, but the tool itself cannot undo a deletion — keep a backup of your project.

## 日本語版について / Japanese version

日本語のメニュー・ボタンで使えて、日本語の句読点（、。）をワンタッチで削除する
機能を加えた **日本語版** もあります → **`TextPlusQuickEdit_JP.py`**
（A Japanese-language version with a one-click "remove Japanese punctuation"
button is also included: `TextPlusQuickEdit_JP.py`.）

![TextPlusQuickEdit Japanese version screenshot](screenshot_jp.png)

## Support

This tool is free and provided as-is, with no guarantee of support or updates.
If it helps your work, you can support development here:

☕ **[ko-fi.com/ryokumi](https://ko-fi.com/ryokumi)**

## License

[MIT](LICENSE) © Ryokumi
