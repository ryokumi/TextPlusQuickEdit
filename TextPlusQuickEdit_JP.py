#!/usr/bin/env python3
# -*- coding: utf-8 -*-
#
# TextPlusQuickEdit（日本語版 / Japanese version）
# Author: Ryokumi
# License: MIT
#
# 現在のタイムラインにある Text+ の文字を一覧表示し、その場で書き換えて
# まとめて保存できるツール。インスペクタで1つずつ開く手間をなくす。
# 検索と置換（句読点の一括削除や、特定の語の一括置き換え）にも対応。
# 複数の映像トラック（V1〜V4 など）の Text+ を1本の時系列にまとめて表示。
# 起動時にどのトラックを読み込むかを選択でき、上下矢印キーで次／前の Text+ へ移動。
# 文字入力に使わない F5 キーで Resolve の再生/停止を切り替え可能。
# 各行の ✕ ボタンでその Text+ クリップをタイムラインから削除でき、
# 「空のText+を削除」ボタンで文字が空のクリップをまとめて掃除できる。
#
# 無料版の DaVinci Resolve で動作（Resolve の Scripts メニューから実行する前提）。
# 追加の Python ライブラリは不要（標準の tkinter のみ）。

import time
import tkinter as tk
from tkinter import ttk, messagebox

version = "1.5.0"

# 再生/停止に使うキー（文字入力に使わないキーを指定）。変更可。
PLAYBACK_KEY = "<F5>"

# 1ページに表示する行数。tkinter は縦に並べられる高さに上限（約32,000ピクセル）
# があり、一度に約460行を超えると途中から表示されなくなるため、ページを分ける。
PAGE_SIZE = 200

# ------------------------- Resolve API 接続 -------------------------
# Resolve の中から実行されると resolve オブジェクトが最初から渡される。
try:
    resolve  # noqa: F821
except NameError:
    from python_get_resolve import GetResolve
    resolve = GetResolve()


# ------------------------- 再生/停止（Resolve へキー送信）-------------------------
# Resolve のウィンドウを一瞬だけ前面にして再生/停止のショートカット（スペース）を送り、
# すぐ編集ウィンドウに戻す。Windows 専用。使えない環境では自動的に無効化される。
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
            # メインウィンドウのタイトルに "Resolve" を含む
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
    """Resolve に再生/停止（スペース）を送る。成功で True。

    再生中は Resolve の反応が遅れることがあり、前面化した直後にスペースを
    送って即座に画面を取り戻すと、キーが Resolve に届かず停止できない。
    そのため前面化後とキー送信後に少し待ちを入れる。
    """
    if not _PLAYBACK_AVAILABLE:
        return False
    hwnd = _find_resolve_hwnd()
    if not hwnd:
        return False
    our = _u.GetForegroundWindow()
    _force_foreground(hwnd)
    # 前面化が効くまで少し待つ(最大約0.3秒)。確認できなくてもキーは送る:
    # Resolveは複数のウィンドウを持つことがあり、確認が取れない=失敗とは
    # 限らないため、ここで送信をやめるとF5が全く効かなくなることがある。
    for _ in range(15):
        if _u.GetForegroundWindow() == hwnd:
            break
        time.sleep(0.02)
    VK_SPACE = 0x20
    KEYEVENTF_KEYUP = 0x0002
    _u.keybd_event(VK_SPACE, 0, 0, 0)
    _u.keybd_event(VK_SPACE, 0, KEYEVENTF_KEYUP, 0)
    time.sleep(0.12)  # Resolve がキーを受け取るまで待ってから画面を戻す
    if our:
        _force_foreground(our)
    return True


def get_context():
    """プロジェクト・タイムラインを取得。無ければ None を返す。"""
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
    """タイムライン上の全映像トラックから Text+ ツールを集める。
    戻り値: [{'track','trackname','start','start_tc','clip','suffix','tool','text','clipobj'}] のリスト
    （トラック順 → 時間順に並べ替え済み）。clipobj は削除に使うタイムラインクリップ本体。"""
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
                    "tool": tool, "text": raw, "clipobj": clip,
                })
    # 時間順（同時刻はトラック順）。複数トラックを1本の時系列に統合して並べる。
    items.sort(key=lambda d: (d["start"], d["track"]))
    return items


def is_blank(text):
    """スペース・改行・全角スペースだけの文字は「空」とみなす。"""
    return not (text or "").strip()


def delete_clips_from_timeline(clips):
    """タイムラインからクリップを削除する。戻り値: (成功したか, エラー文)。
    リップル削除はしない（他のクリップの位置は動かさず、跡は空きになる）。"""
    _, timeline = get_context()
    if not timeline:
        return False, "タイムラインが見つかりません"
    try:
        ok = timeline.DeleteClips(clips, False)
    except Exception:
        # 古い Resolve では第2引数（リップルの有無）が無い場合がある
        try:
            ok = timeline.DeleteClips(clips)
        except Exception as err:
            return False, str(err)
    return bool(ok), ""


# ------------------------- GUI -------------------------

def main():
    root = tk.Tk()
    root.title("TextPlusQuickEdit " + version)
    root.geometry("780x620")
    root.minsize(560, 400)

    state = {
        "entries": [],          # 表示中ページの [{'item':..., 'widget':...}]
        "items": [],            # 全 Text+（ページをまたいで保持。'current'=編集中の文字）
        "page": 0,              # 表示中のページ番号（0はじまり）
        "selected_tracks": None,  # 表示するトラック番号の集合（None=未設定）
    }

    # --- 上部バー ---
    top = ttk.Frame(root, padding=(10, 8))
    top.pack(side="top", fill="x")
    ttk.Label(top, text="タイムライン上の Text+ の文字を編集できます。",
              font=("Meiryo", 10, "bold")).pack(side="left")
    status_var = tk.StringVar(value="")
    ttk.Label(top, textvariable=status_var, foreground="#1a6").pack(side="right")

    # --- 検索と置換 ---
    # ボタンの command は lambda 経由なので、do_replace / do_remove_punct が
    # この後で定義されていてもクリック時に正しく呼ばれる。
    repl = ttk.LabelFrame(root, text="検索と置換", padding=(10, 6))
    repl.pack(side="top", fill="x", padx=10, pady=(2, 0))
    search_var = tk.StringVar()
    replace_var = tk.StringVar()
    ttk.Label(repl, text="検索:").grid(row=0, column=0, sticky="e", padx=(0, 4), pady=2)
    ttk.Entry(repl, textvariable=search_var).grid(row=0, column=1, sticky="we", pady=2)
    ttk.Label(repl, text="置換後:").grid(row=0, column=2, sticky="e", padx=(8, 4), pady=2)
    ttk.Entry(repl, textvariable=replace_var).grid(row=0, column=3, sticky="we", pady=2)
    ttk.Button(repl, text="すべて置換",
               command=lambda: do_replace(search_var.get(), replace_var.get())).grid(row=0, column=4, padx=(8, 0))
    ttk.Label(repl, text="置換後を空にすると削除になります（例：「、」を空にする）",
              foreground="#777").grid(row=1, column=0, columnspan=4, sticky="w", pady=(2, 0))
    ttk.Button(repl, text="句読点（、。）を削除",
               command=lambda: do_remove_punct()).grid(row=1, column=4, padx=(8, 0), pady=(2, 0))
    repl.columnconfigure(1, weight=1)
    repl.columnconfigure(3, weight=1)

    # --- ページ切り替えバー ---
    # 「検索と置換」「句読点削除」「すべて保存」はページに関係なく全行が対象。
    nav = ttk.Frame(root, padding=(10, 4))
    nav.pack(side="top", fill="x")
    page_var = tk.StringVar(value="")
    prev_btn = ttk.Button(nav, text=f"← 前の{PAGE_SIZE}件", command=lambda: goto_page(-1))
    prev_btn.pack(side="left")
    next_btn = ttk.Button(nav, text=f"次の{PAGE_SIZE}件 →", command=lambda: goto_page(1))
    next_btn.pack(side="left", padx=(6, 0))
    ttk.Label(nav, textvariable=page_var).pack(side="left", padx=(10, 0))

    # --- スクロール可能なリスト領域 ---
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
        # フォーカス先の入力欄がスクロール外なら、見える位置まで自動スクロールする。
        try:
            canvas.update_idletasks()
            total_h = inner.winfo_height()
            if total_h <= 0:
                return
            y = widget.winfo_rooty() - inner.winfo_rooty()
            canvas.yview_moveto(max(0.0, (y - 20) / total_h))
        except Exception:
            pass

    def focus_widget(w):
        w.focus_set()
        w.mark_set("insert", "1.0")  # カーソルを文字の先頭に
        ensure_visible(w)

    def focus_entry(offset, from_widget):
        # from_widget から offset（+1=次, -1=前）の入力欄へ移動。
        # ページの端まで来たら自動的に前後のページへ切り替わる。
        widgets = [e["widget"] for e in state["entries"]]
        if not widgets:
            return "break"
        try:
            i = widgets.index(from_widget)
        except ValueError:
            return "break"
        j = i + offset
        if j >= len(widgets):
            if state["page"] < total_pages() - 1:
                goto_page(1, focus="first")
                return "break"
            j = 0  # 最終ページでは先頭の行に戻る
        elif j < 0:
            if state["page"] > 0:
                goto_page(-1, focus="last")
                return "break"
            j = len(widgets) - 1  # 先頭ページでは末尾の行に回る
        focus_widget(widgets[j])
        return "break"

    def on_tab(event, forward=True):
        # Tab/Shift+Tab で次／前の入力欄へ移動（タブ文字は挿入しない）。
        return focus_entry(1 if forward else -1, event.widget)

    def on_arrow(event, down=True):
        # 下／上矢印で入力欄を移動。ただし複数行の文字のときは、欄の中で
        # 行を移動できる間は通常どおり動かし、端の行で押したときだけ隣の欄へ。
        w = event.widget
        cur_line = int(w.index("insert").split(".")[0])
        last_line = int(w.index("end-1c").split(".")[0])
        if down:
            if cur_line < last_line:
                return  # 欄の中で1行下へ（既定動作にまかせる）
        else:
            if cur_line > 1:
                return  # 欄の中で1行上へ（既定動作にまかせる）
        return focus_entry(1 if down else -1, w)

    def sync_page():
        # 表示中ページの入力欄の文字を items 側に控える。
        # ページ切り替え・置換・保存の前に必ず呼ぶ（編集内容を失わないため）。
        for e in state["entries"]:
            e["item"]["current"] = e["widget"].get("1.0", "end-1c")

    def total_pages():
        return max(1, (len(state["items"]) + PAGE_SIZE - 1) // PAGE_SIZE)

    def build_page(focus=None, scroll=0.0):
        for child in inner.winfo_children():
            child.destroy()
        state["entries"] = []
        items = state["items"]
        pages = total_pages()
        state["page"] = min(max(0, state["page"]), pages - 1)
        start = state["page"] * PAGE_SIZE
        shown = items[start:start + PAGE_SIZE]
        page_var.set(f"{start + 1}〜{start + len(shown)}行目 / 全{len(items)}件" if items else "")
        prev_btn.state(["disabled"] if state["page"] <= 0 else ["!disabled"])
        next_btn.state(["disabled"] if state["page"] >= pages - 1 else ["!disabled"])
        if not shown:
            ttk.Label(inner, text="表示する Text+ がありません（トラックの選択や「再読み込み」をお試しください）。",
                      foreground="#a00").pack(anchor="w", pady=20)
            return
        # 複数トラックを1本の時系列にまとめて、上から時間順に並べる（番号は全体通し）。
        for n, it in enumerate(shown, start=start + 1):
            title = f"{n}.  {it['start_tc']}  [V{it['track']}]  | {it['clip']}{it['suffix']}"
            box = ttk.LabelFrame(inner, text=title, padding=(8, 4))
            box.pack(fill="x", expand=True, pady=4, padx=2)
            lines = max(1, min(6, it["current"].count("\n") + 1))
            txt = tk.Text(box, height=lines, wrap="word", font=("Meiryo", 11))
            txt.insert("1.0", it["current"])
            txt.grid(row=0, column=0, sticky="we")
            # この行（クリップ）をタイムラインから削除するボタン
            ttk.Button(box, text="✕ 削除", width=7,
                       command=lambda i=it: delete_row(i)).grid(row=0, column=1, sticky="n", padx=(6, 0))
            box.columnconfigure(0, weight=1)
            # 上下矢印で欄を移動（複数行は端の行でだけ隣の欄へ）。
            txt.bind("<Down>", lambda e: on_arrow(e, True))
            txt.bind("<Up>", lambda e: on_arrow(e, False))
            # Tab も「次／前へ移動」として残す（タブ文字が入るのを防ぐため）。
            txt.bind("<Tab>", lambda e: on_tab(e, True))
            txt.bind("<Shift-Tab>", lambda e: on_tab(e, False))
            txt.bind("<Shift-ISO_Left_Tab>", lambda e: on_tab(e, False))
            state["entries"].append({"item": it, "widget": txt})
        inner.update_idletasks()
        canvas.configure(scrollregion=canvas.bbox("all"))
        canvas.yview_moveto(scroll)
        if focus and state["entries"]:
            focus_widget(state["entries"][0 if focus == "first" else -1]["widget"])

    def goto_page(delta, focus=None):
        sync_page()
        new_page = min(max(0, state["page"] + delta), total_pages() - 1)
        if new_page == state["page"]:
            return
        state["page"] = new_page
        build_page(focus=focus)

    def show_track_dialog(available):
        # available: [(track, trackname, count)] を昇順で。戻り値: 選択されたtrackの集合 or None（キャンセル）。
        dlg = tk.Toplevel(root)
        dlg.title("読み込むトラックを選択")
        dlg.transient(root)
        dlg.grab_set()
        ttk.Label(dlg, text="どのトラックの Text+ を読み込みますか？",
                  font=("Meiryo", 10, "bold"), padding=(12, 10)).pack(anchor="w")
        body = ttk.Frame(dlg, padding=(14, 0))
        body.pack(fill="both", expand=True)
        vars_by_track = {}
        prev = state["selected_tracks"]
        for tr, name, cnt in available:
            checked = True if prev is None else (tr in prev)
            v = tk.BooleanVar(value=checked)
            vars_by_track[tr] = v
            ttk.Checkbutton(body, variable=v,
                            text=f"V{tr}（{name}）— Text+ {cnt}個").pack(anchor="w", pady=2)
        result = {"set": None}

        def set_all(flag):
            for v in vars_by_track.values():
                v.set(flag)

        def on_ok():
            result["set"] = {tr for tr, v in vars_by_track.items() if v.get()}
            dlg.destroy()

        btns = ttk.Frame(dlg, padding=(12, 10))
        btns.pack(fill="x")
        ttk.Button(btns, text="すべて選択", command=lambda: set_all(True)).pack(side="left")
        ttk.Button(btns, text="すべて解除", command=lambda: set_all(False)).pack(side="left", padx=(6, 0))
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
                                   "開いているタイムラインが見つかりません。\nResolve でタイムラインを開いてから「再読み込み」を押してください。")
            state["items"] = []
            build_page()
            return
        fps = get_fps(project, timeline)
        all_items = collect_textplus(timeline, fps)
        if not all_items:
            state["items"] = []
            build_page()
            status_var.set("このタイムラインには Text+ が見つかりませんでした")
            return
        # Text+ を含むトラック（番号・名前・個数）を導出
        avail = {}
        for it in all_items:
            tr = it["track"]
            if tr not in avail:
                avail[tr] = [it["trackname"], 0]
            avail[tr][1] += 1
        available = [(tr, avail[tr][0], avail[tr][1]) for tr in sorted(avail)]

        # 起動時や「トラックを選び直す」ではダイアログを表示。未設定でも表示。
        if ask or state["selected_tracks"] is None:
            chosen = show_track_dialog(available)
            if chosen is None:
                return  # キャンセル：現状維持
            state["selected_tracks"] = chosen
        else:
            # 既存選択のうち、今もうあるトラックだけに絞る
            state["selected_tracks"] = {tr for tr in state["selected_tracks"] if tr in avail}

        sel = state["selected_tracks"]
        items = [it for it in all_items if it["track"] in sel]
        for it in items:
            it["current"] = it["text"]
        state["items"] = items
        state["page"] = 0
        build_page()
        if sel:
            tracks_label = "、".join(f"V{tr}" for tr in sorted(sel))
            status_var.set(f"{len(items)} 個の Text+ を表示（{tracks_label}）")
        else:
            status_var.set("表示するトラックが選ばれていません（「トラックを選び直す」で選択）")

    def reload_list():
        load_items(ask=False)

    def choose_tracks():
        load_items(ask=True)

    def do_replace(search, replace):
        # 全ページの文字に対して一括置換する。実際の Text+ には
        # 「すべて保存」を押すまで反映されない（確認のための一段階）。
        if not search:
            status_var.set("検索する文字を入力してください")
            return
        sync_page()
        items = state["items"]
        if not items:
            status_var.set("置換する Text+ がありません")
            return
        total = 0
        for it in items:
            n = it["current"].count(search)
            if n:
                it["current"] = it["current"].replace(search, replace)
                total += n
        if total:
            build_page(scroll=canvas.yview()[0])
            status_var.set(f"{total} 箇所を置換しました（全ページ対象・反映するには「すべて保存」）")
        else:
            status_var.set("該当する文字は見つかりませんでした")

    def do_remove_punct():
        sync_page()
        items = state["items"]
        if not items:
            status_var.set("対象の Text+ がありません")
            return
        marks = ["、", "。", "，", "．"]
        total = 0
        for it in items:
            new = it["current"]
            cnt = 0
            for m in marks:
                cnt += new.count(m)
                new = new.replace(m, "")
            if cnt:
                it["current"] = new
                total += cnt
        if total:
            build_page(scroll=canvas.yview()[0])
            status_var.set(f"句読点を {total} 個削除しました（全ページ対象・反映するには「すべて保存」）")
        else:
            status_var.set("句読点は見つかりませんでした")

    def save_all():
        sync_page()
        items = state["items"]
        if not items:
            status_var.set("保存する Text+ がありません")
            return
        changed, failed = 0, 0
        for it in items:
            new_text = it["current"]
            if new_text == it["text"]:
                continue
            try:
                it["tool"].SetInput("StyledText", new_text)
                it["text"] = new_text
                changed += 1
            except Exception as err:
                failed += 1
                print(f"保存に失敗: {err}")
        if failed:
            status_var.set(f"{changed} 件保存、{failed} 件失敗")
            messagebox.showerror("TextPlusQuickEdit", f"{failed} 件の保存に失敗しました。詳細はコンソールを確認してください。")
        elif changed:
            status_var.set(f"{changed} 件の Text+ を保存しました")
        else:
            status_var.set("変更はありませんでした")

    def remove_deleted_from_list(clips):
        # 削除済みクリップの行を一覧から取り除き、表示を作り直す。
        dead = {id(c) for c in clips}
        state["items"] = [x for x in state["items"] if id(x["clipobj"]) not in dead]
        build_page(scroll=canvas.yview()[0])

    def delete_row(it):
        # 行の ✕ ボタン：その Text+ クリップをタイムラインから削除する。
        sync_page()  # 他の行の編集中の文字を失わないため
        clip = it["clipobj"]
        siblings = [x for x in state["items"] if x["clipobj"] is clip]
        preview = (it["current"].splitlines() or [""])[0]
        if len(preview) > 20:
            preview = preview[:20] + "…"
        if is_blank(it["current"]):
            preview = "（空）"
        msg = (f"このText+をタイムラインから削除しますか？\n\n"
               f"{it['start_tc']}  [V{it['track']}]  {it['clip']}\n「{preview}」")
        if len(siblings) > 1:
            msg += f"\n\n※このクリップには Text+ が {len(siblings)} 個入っており、クリップごとまとめて削除されます。"
        msg += "\n\n※削除はこのツールでは元に戻せません。"
        if not messagebox.askyesno("削除の確認", msg):
            return
        ok, err = delete_clips_from_timeline([clip])
        if not ok:
            messagebox.showerror("TextPlusQuickEdit",
                                 "削除できませんでした。「再読み込み」を押してから、もう一度お試しください。"
                                 + (f"\n\n詳細: {err}" if err else ""))
            return
        remove_deleted_from_list([clip])
        status_var.set("1 個のクリップをタイムラインから削除しました")

    def delete_blanks():
        # 文字が空になっている Text+ クリップをまとめて削除する。
        # 画面上で空にしただけ（未保存）の行も対象になる。
        sync_page()
        items = state["items"]
        if not items:
            status_var.set("対象の Text+ がありません")
            return
        # クリップ単位でまとめ、中の Text+ が全部空のクリップだけを対象にする
        by_clip = {}
        for it in items:
            by_clip.setdefault(id(it["clipobj"]), []).append(it)
        targets = [g[0]["clipobj"] for g in by_clip.values()
                   if all(is_blank(x["current"]) for x in g)]
        if not targets:
            status_var.set("文字が空の Text+ は見つかりませんでした")
            return
        if not messagebox.askyesno("削除の確認",
                                   f"文字が空の Text+ クリップが {len(targets)} 個見つかりました。\n"
                                   f"タイムラインから削除しますか？\n\n"
                                   f"※映像や音声のクリップには触りません。\n"
                                   f"※削除はこのツールでは元に戻せません。"):
            return
        ok, err = delete_clips_from_timeline(targets)
        if not ok:
            messagebox.showerror("TextPlusQuickEdit",
                                 "削除できませんでした。「再読み込み」を押してから、もう一度お試しください。"
                                 + (f"\n\n詳細: {err}" if err else ""))
            return
        remove_deleted_from_list(targets)
        status_var.set(f"空の Text+ {len(targets)} 個をタイムラインから削除しました")

    def toggle_playback(event=None):
        # 文字入力中でも F5 で Resolve の再生/停止を切り替える。
        if not _PLAYBACK_AVAILABLE:
            status_var.set("この環境では再生キーを使えません")
            return "break"
        if send_play_pause():
            status_var.set("▶/⏸ 再生・停止を切り替えました（F5）")
        else:
            status_var.set("Resolve に再生キーを送れませんでした（もう一度 F5 を押してください）")
        return "break"

    # --- 下部バー ---
    bottom = ttk.Frame(root, padding=(10, 8))
    bottom.pack(side="bottom", fill="x")
    ttk.Button(bottom, text="再読み込み", command=reload_list).pack(side="left")
    ttk.Button(bottom, text="トラックを選び直す", command=choose_tracks).pack(side="left", padx=(8, 0))
    ttk.Button(bottom, text="▶/⏸ 再生・停止 (F5)", command=toggle_playback).pack(side="left", padx=(8, 0))
    save_btn = ttk.Button(bottom, text="すべて保存", command=save_all)
    save_btn.pack(side="right")
    ttk.Button(bottom, text="空のText+を削除", command=delete_blanks).pack(side="right", padx=(0, 10))

    # F5（文字入力に使わないキー）で再生/停止。入力欄にフォーカスがあっても効くよう bind_all。
    root.bind_all(PLAYBACK_KEY, toggle_playback)

    # 起動時にトラック選択画面を出してから一覧を表示する。
    load_items(ask=True)
    root.focus_force()
    root.mainloop()


if __name__ == "__main__":
    main()
