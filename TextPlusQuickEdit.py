#!/usr/bin/env python3
# -*- coding: utf-8 -*-
#
# TextPlusQuickEdit
# Author: Ryokumi
# License: MIT
#
# Lists the text of every Text+ in the current timeline so you can edit them
# all in one place and save them together, instead of opening each one in the
# Inspector. Includes a "Find & Replace" that works across the whole timeline.
# Text+ titles from multiple video tracks (V1-V4, etc.) are merged into a
# single chronological list. On launch you can choose which tracks to load,
# and the Up/Down arrow keys move to the next/previous Text+.
# Press F5 to toggle Resolve's play/pause (Windows only).
#
# Works with the free version of DaVinci Resolve (run it from Resolve's
# Scripts menu). No extra Python libraries required (standard tkinter only).

import tkinter as tk
from tkinter import ttk, messagebox

version = "1.4.0"

# Key used to toggle play/pause (pick a key you don't type with). Editable.
PLAYBACK_KEY = "<F5>"

# ------------------------- Resolve API connection -------------------------
# When run from inside Resolve, the `resolve` object is provided automatically.
try:
    resolve  # noqa: F821
except NameError:
    from python_get_resolve import GetResolve
    resolve = GetResolve()


# ------------------------- Play/Pause (send key to Resolve) -------------------------
# Briefly bring Resolve's window to the front, send the play/pause shortcut
# (Space), then return focus to this window. Windows only. Automatically
# disabled where it can't be used.
_PLAYBACK_AVAILABLE = False
try:
    import ctypes
    from ctypes import wintypes

    _u = ctypes.windll.user32
    _k = ctypes.windll.kernel32
    _u.GetForegroundWindow.restype = wintypes.HWND
    _u.SetForegroundWindow.argtypes = [wintypes.HWND]
    _u.SetForegroundWindow.restype = wintypes.BOOL
    _u.GetWindowThreadProcessId.argtypes = [wintypes.HWND, wintypes.LPDWORD]
    _u.GetWindowThreadProcessId.restype = wintypes.DWORD
    _u.AttachThreadInput.argtypes = [wintypes.DWORD, wintypes.DWORD, wintypes.BOOL]
    _u.AttachThreadInput.restype = wintypes.BOOL
    _u.IsWindowVisible.argtypes = [wintypes.HWND]
    _u.GetWindowTextLengthW.argtypes = [wintypes.HWND]
    _u.GetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
    _u.keybd_event.argtypes = [wintypes.BYTE, wintypes.BYTE, wintypes.DWORD, ctypes.c_void_p]
    _k.GetCurrentThreadId.restype = wintypes.DWORD
    _ENUMPROC = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    _u.EnumWindows.argtypes = [_ENUMPROC, wintypes.LPARAM]
    _PLAYBACK_AVAILABLE = True
except Exception:
    _PLAYBACK_AVAILABLE = False


def _find_resolve_hwnd():
    found = []

    def _cb(hwnd, lparam):
        try:
            if not _u.IsWindowVisible(hwnd):
                return True
            ln = _u.GetWindowTextLengthW(hwnd)
            if ln <= 0:
                return True
            buf = ctypes.create_unicode_buffer(ln + 1)
            _u.GetWindowTextW(hwnd, buf, ln + 1)
            title = buf.value
            # The main window's title contains "Resolve".
            if "DaVinci Resolve" in title or title.strip() == "Resolve":
                found.append(hwnd)
        except Exception:
            pass
        return True

    _u.EnumWindows(_ENUMPROC(_cb), 0)
    return found[0] if found else None


def _force_foreground(hwnd):
    try:
        fg = _u.GetForegroundWindow()
        cur = _k.GetCurrentThreadId()
        th_fore = _u.GetWindowThreadProcessId(fg, None)
        th_tgt = _u.GetWindowThreadProcessId(hwnd, None)
        _u.AttachThreadInput(cur, th_fore, True)
        _u.AttachThreadInput(cur, th_tgt, True)
        _u.SetForegroundWindow(hwnd)
        _u.AttachThreadInput(cur, th_tgt, False)
        _u.AttachThreadInput(cur, th_fore, False)
    except Exception:
        pass


def send_play_pause():
    """Send play/pause (Space) to Resolve. Returns True on success."""
    if not _PLAYBACK_AVAILABLE:
        return False
    hwnd = _find_resolve_hwnd()
    if not hwnd:
        return False
    our = _u.GetForegroundWindow()
    _force_foreground(hwnd)
    VK_SPACE = 0x20
    KEYEVENTF_KEYUP = 0x0002
    _u.keybd_event(VK_SPACE, 0, 0, 0)
    _u.keybd_event(VK_SPACE, 0, KEYEVENTF_KEYUP, 0)
    if our:
        _force_foreground(our)
    return True


def get_context():
    """Get the project and timeline. Returns None if not available."""
    pm = resolve.GetProjectManager()
    project = pm.GetCurrentProject()
    if not project:
        return None, None
    timeline = project.GetCurrentTimeline()
    return project, timeline


def get_fps(project, timeline):
    for obj in (timeline, project):
        if not obj:
            continue
        try:
            v = obj.GetSetting("timelineFrameRate")
            if v:
                return float(v)
        except Exception:
            pass
    return 30.0


def frame_to_tc(frame, fps):
    try:
        fps_i = int(round(fps))
        if fps_i <= 0:
            return str(int(frame))
        f = int(frame)
        h = f // (3600 * fps_i)
        m = (f // (60 * fps_i)) % 60
        s = (f // fps_i) % 60
        ff = f % fps_i
        return f"{h:02d}:{m:02d}:{s:02d}:{ff:02d}"
    except Exception:
        return str(int(frame))


def collect_textplus(timeline, fps):
    """Collect every Text+ tool from all video tracks in the timeline.
    Returns: a list of
    {'track','trackname','start','start_tc','clip','suffix','tool','text'}
    (sorted by track, then by time)."""
    items = []
    if not timeline:
        return items

    track_count = timeline.GetTrackCount("video")
    for ti in range(1, track_count + 1):
        track_name = timeline.GetTrackName("video", ti) or f"V{ti}"
        clips = timeline.GetItemListInTrack("video", ti)
        if not clips:
            continue
        for clip in clips:
            try:
                if clip.GetFusionCompCount() <= 0:
                    continue
            except Exception:
                continue
            comp = clip.GetFusionCompByIndex(1)
            if not comp:
                continue
            try:
                tools = comp.GetToolList(False, "TextPlus")
            except Exception:
                tools = None
            if not tools:
                continue

            tool_values = list(tools.values()) if hasattr(tools, "values") else list(tools)
            try:
                start_frame = int(clip.GetStart())
            except Exception:
                start_frame = 0
            start_tc = frame_to_tc(start_frame, fps)
            clip_name = clip.GetName() or "Text+"
            for idx, tool in enumerate(tool_values, start=1):
                try:
                    raw = tool.GetInput("StyledText")
                except Exception:
                    raw = ""
                if raw is None:
                    raw = ""
                if not isinstance(raw, str):
                    raw = str(raw)
                suffix = f" / Text+{idx}" if len(tool_values) > 1 else ""
                items.append({
                    "track": ti, "trackname": track_name,
                    "start": start_frame, "start_tc": start_tc,
                    "clip": clip_name, "suffix": suffix,
                    "tool": tool, "text": raw,
                })
    # Sort by time (ties broken by track). Multiple tracks are merged into
    # one chronological list.
    items.sort(key=lambda d: (d["start"], d["track"]))
    return items


# ------------------------- GUI -------------------------

def main():
    root = tk.Tk()
    root.title("TextPlusQuickEdit " + version)
    root.geometry("780x620")
    root.minsize(560, 400)

    state = {
        "entries": [],          # [{'tool':..., 'widget':..., 'original':...}]
        "selected_tracks": None,  # set of track numbers to show (None = unset)
    }

    # --- Top bar ---
    top = ttk.Frame(root, padding=(10, 8))
    top.pack(side="top", fill="x")
    ttk.Label(top, text="Edit the text of every Text+ in the timeline.",
              font=("Segoe UI", 10, "bold")).pack(side="left")
    status_var = tk.StringVar(value="")
    ttk.Label(top, textvariable=status_var, foreground="#1a6").pack(side="right")

    # --- Find & Replace ---
    # The button commands go through lambdas, so do_replace is found correctly
    # at click time even though it's defined later.
    repl = ttk.LabelFrame(root, text="Find & Replace", padding=(10, 6))
    repl.pack(side="top", fill="x", padx=10, pady=(2, 0))
    search_var = tk.StringVar()
    replace_var = tk.StringVar()
    ttk.Label(repl, text="Find:").grid(row=0, column=0, sticky="e", padx=(0, 4), pady=2)
    ttk.Entry(repl, textvariable=search_var).grid(row=0, column=1, sticky="we", pady=2)
    ttk.Label(repl, text="Replace with:").grid(row=0, column=2, sticky="e", padx=(8, 4), pady=2)
    ttk.Entry(repl, textvariable=replace_var).grid(row=0, column=3, sticky="we", pady=2)
    ttk.Button(repl, text="Replace All",
               command=lambda: do_replace(search_var.get(), replace_var.get())).grid(row=0, column=4, padx=(8, 0))
    ttk.Label(repl, text="Leave \"Replace with\" empty to delete the matched text.",
              foreground="#777").grid(row=1, column=0, columnspan=5, sticky="w", pady=(2, 0))
    repl.columnconfigure(1, weight=1)
    repl.columnconfigure(3, weight=1)

    # --- Scrollable list area ---
    mid = ttk.Frame(root)
    mid.pack(side="top", fill="both", expand=True, padx=10)
    canvas = tk.Canvas(mid, highlightthickness=0)
    scrollbar = ttk.Scrollbar(mid, orient="vertical", command=canvas.yview)
    inner = ttk.Frame(canvas)
    inner.bind("<Configure>", lambda e: canvas.configure(scrollregion=canvas.bbox("all")))
    canvas_window = canvas.create_window((0, 0), window=inner, anchor="nw")
    canvas.bind("<Configure>", lambda e: canvas.itemconfig(canvas_window, width=e.width))
    canvas.configure(yscrollcommand=scrollbar.set)
    canvas.pack(side="left", fill="both", expand=True)
    scrollbar.pack(side="right", fill="y")

    def _on_mousewheel(event):
        canvas.yview_scroll(int(-1 * (event.delta / 120)), "units")
    canvas.bind_all("<MouseWheel>", _on_mousewheel)

    def ensure_visible(widget):
        # If the focused entry is off-screen, scroll until it's visible.
        try:
            canvas.update_idletasks()
            total_h = inner.winfo_height()
            if total_h <= 0:
                return
            y = widget.winfo_rooty() - inner.winfo_rooty()
            canvas.yview_moveto(max(0.0, (y - 20) / total_h))
        except Exception:
            pass

    def focus_entry(offset, from_widget):
        # Move from from_widget by offset (+1 = next, -1 = previous).
        # Cursor goes to the start of the text.
        widgets = [e["widget"] for e in state["entries"]]
        if not widgets:
            return "break"
        try:
            i = widgets.index(from_widget)
        except ValueError:
            return "break"
        j = (i + offset) % len(widgets)
        nxt = widgets[j]
        nxt.focus_set()
        nxt.mark_set("insert", "1.0")  # cursor to the start of the text
        ensure_visible(nxt)
        return "break"

    def on_tab(event, forward=True):
        # Tab / Shift+Tab move to the next/previous entry (no tab character).
        return focus_entry(1 if forward else -1, event.widget)

    def on_arrow(event, down=True):
        # Down/Up arrows move between entries. But for multi-line text, move
        # within the entry while possible and only jump to the neighbour
        # entry when pressed on the edge line.
        w = event.widget
        cur_line = int(w.index("insert").split(".")[0])
        last_line = int(w.index("end-1c").split(".")[0])
        if down:
            if cur_line < last_line:
                return  # move down one line within the entry (default behavior)
        else:
            if cur_line > 1:
                return  # move up one line within the entry (default behavior)
        return focus_entry(1 if down else -1, w)

    def build_rows(items):
        for child in inner.winfo_children():
            child.destroy()
        state["entries"] = []
        if not items:
            ttk.Label(inner, text="No Text+ to show (try choosing tracks or \"Reload\").",
                      foreground="#a00").pack(anchor="w", pady=20)
            return
        # Merge multiple tracks into one chronological list, top to bottom.
        for n, it in enumerate(items, start=1):
            title = f"{n}.  {it['start_tc']}  [V{it['track']}]  | {it['clip']}{it['suffix']}"
            box = ttk.LabelFrame(inner, text=title, padding=(8, 4))
            box.pack(fill="x", expand=True, pady=4, padx=2)
            lines = max(1, min(6, it["text"].count("\n") + 1))
            txt = tk.Text(box, height=lines, wrap="word", font=("Segoe UI", 11))
            txt.insert("1.0", it["text"])
            txt.pack(fill="x", expand=True)
            # Up/Down arrows move between entries (multi-line jumps only on the edge line).
            txt.bind("<Down>", lambda e: on_arrow(e, True))
            txt.bind("<Up>", lambda e: on_arrow(e, False))
            # Keep Tab as "move to next/previous" (prevents inserting a tab character).
            txt.bind("<Tab>", lambda e: on_tab(e, True))
            txt.bind("<Shift-Tab>", lambda e: on_tab(e, False))
            txt.bind("<Shift-ISO_Left_Tab>", lambda e: on_tab(e, False))
            state["entries"].append({"tool": it["tool"], "widget": txt, "original": it["text"]})

    def show_track_dialog(available):
        # available: [(track, trackname, count)] in ascending order.
        # Returns the set of selected tracks, or None (cancelled).
        dlg = tk.Toplevel(root)
        dlg.title("Choose tracks to load")
        dlg.transient(root)
        dlg.grab_set()
        ttk.Label(dlg, text="Which tracks' Text+ do you want to load?",
                  font=("Segoe UI", 10, "bold"), padding=(12, 10)).pack(anchor="w")
        body = ttk.Frame(dlg, padding=(14, 0))
        body.pack(fill="both", expand=True)
        vars_by_track = {}
        prev = state["selected_tracks"]
        for tr, name, cnt in available:
            checked = True if prev is None else (tr in prev)
            v = tk.BooleanVar(value=checked)
            vars_by_track[tr] = v
            ttk.Checkbutton(body, variable=v,
                            text=f"V{tr} ({name}) - {cnt} Text+").pack(anchor="w", pady=2)
        result = {"set": None}

        def set_all(flag):
            for v in vars_by_track.values():
                v.set(flag)

        def on_ok():
            result["set"] = {tr for tr, v in vars_by_track.items() if v.get()}
            dlg.destroy()

        btns = ttk.Frame(dlg, padding=(12, 10))
        btns.pack(fill="x")
        ttk.Button(btns, text="Select All", command=lambda: set_all(True)).pack(side="left")
        ttk.Button(btns, text="Clear All", command=lambda: set_all(False)).pack(side="left", padx=(6, 0))
        ttk.Button(btns, text="OK", command=on_ok).pack(side="right")
        dlg.update_idletasks()
        dlg.minsize(320, 160)
        root.wait_window(dlg)
        return result["set"]

    def load_items(ask):
        project, timeline = get_context()
        if not timeline:
            status_var.set("")
            messagebox.showwarning("TextPlusQuickEdit",
                                   "No open timeline found.\nOpen a timeline in Resolve, then click \"Reload\".")
            build_rows([])
            return
        fps = get_fps(project, timeline)
        all_items = collect_textplus(timeline, fps)
        if not all_items:
            build_rows([])
            status_var.set("No Text+ found in this timeline.")
            return
        # Derive the tracks that contain Text+ (number, name, count).
        avail = {}
        for it in all_items:
            tr = it["track"]
            if tr not in avail:
                avail[tr] = [it["trackname"], 0]
            avail[tr][1] += 1
        available = [(tr, avail[tr][0], avail[tr][1]) for tr in sorted(avail)]

        # Show the dialog on launch or on "Choose tracks". Also when unset.
        if ask or state["selected_tracks"] is None:
            chosen = show_track_dialog(available)
            if chosen is None:
                return  # cancelled: keep current state
            state["selected_tracks"] = chosen
        else:
            # Keep only the tracks that still exist.
            state["selected_tracks"] = {tr for tr in state["selected_tracks"] if tr in avail}

        sel = state["selected_tracks"]
        items = [it for it in all_items if it["track"] in sel]
        build_rows(items)
        if sel:
            tracks_label = ", ".join(f"V{tr}" for tr in sorted(sel))
            status_var.set(f"Showing {len(items)} Text+ ({tracks_label})")
        else:
            status_var.set("No tracks selected (use \"Choose tracks\").")

    def reload_list():
        load_items(ask=False)

    def choose_tracks():
        load_items(ask=True)

    def do_replace(search, replace):
        # Replace across the on-screen list. The actual Text+ titles are not
        # changed until you click "Save All" (one confirmation step).
        if not search:
            status_var.set("Enter the text to find.")
            return
        entries = state["entries"]
        if not entries:
            status_var.set("No Text+ to replace.")
            return
        total = 0
        for e in entries:
            w = e["widget"]
            cur = w.get("1.0", "end-1c")
            n = cur.count(search)
            if n:
                w.delete("1.0", "end")
                w.insert("1.0", cur.replace(search, replace))
                total += n
        if total:
            status_var.set(f"Replaced {total} occurrence(s) (click \"Save All\" to apply).")
        else:
            status_var.set("No matches found.")

    def save_all():
        entries = state["entries"]
        if not entries:
            status_var.set("Nothing to save.")
            return
        changed, failed = 0, 0
        for e in entries:
            new_text = e["widget"].get("1.0", "end-1c")
            if new_text == e["original"]:
                continue
            try:
                e["tool"].SetInput("StyledText", new_text)
                e["original"] = new_text
                changed += 1
            except Exception as err:
                failed += 1
                print(f"Save failed: {err}")
        if failed:
            status_var.set(f"Saved {changed}, failed {failed}.")
            messagebox.showerror("TextPlusQuickEdit", f"Failed to save {failed} item(s). See the console for details.")
        elif changed:
            status_var.set(f"Saved {changed} Text+.")
        else:
            status_var.set("No changes to save.")

    def toggle_playback(event=None):
        # Toggle Resolve play/pause with F5, even while typing.
        if not _PLAYBACK_AVAILABLE:
            status_var.set("Play key is not available in this environment.")
            return "break"
        if send_play_pause():
            status_var.set("Toggled play/pause (F5).")
        else:
            status_var.set("DaVinci Resolve window not found.")
        return "break"

    # --- Bottom bar ---
    bottom = ttk.Frame(root, padding=(10, 8))
    bottom.pack(side="bottom", fill="x")
    ttk.Button(bottom, text="Reload", command=reload_list).pack(side="left")
    ttk.Button(bottom, text="Choose tracks", command=choose_tracks).pack(side="left", padx=(8, 0))
    ttk.Button(bottom, text="Play/Pause (F5)", command=toggle_playback).pack(side="left", padx=(8, 0))
    save_btn = ttk.Button(bottom, text="Save All", command=save_all)
    save_btn.pack(side="right")

    # F5 (a key you don't type with) toggles play/pause. bind_all so it works
    # even when an entry has focus.
    root.bind_all(PLAYBACK_KEY, toggle_playback)

    # Show the track-selection dialog first, then the list.
    load_items(ask=True)
    root.focus_force()
    root.mainloop()


if __name__ == "__main__":
    main()
