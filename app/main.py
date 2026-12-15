"""VidCatch – giao diện Windows (tkinter), tông cam đen."""
from __future__ import annotations

import os
import queue
import subprocess
import sys
import threading
import time
import tkinter as tk
import webbrowser
from tkinter import filedialog, messagebox, ttk

import core
from core import APP_NAME, IS_WIN, PORT, QUALITIES, VERSION

try:
    import pystray
    from PIL import Image
except Exception:  # khay hệ thống là tùy chọn
    pystray = None

# ------------------------------------------------------------------ theme
C = dict(
    bg="#0e0e10", panel="#151518", card="#1c1c20", card2="#232328", border="#2c2c33",
    text="#f3f3f5", sub="#9b9ba5", mute="#6b6b75",
    orange="#ff7a00", orange_h="#ff9533", orange_d="#c75f00", orange_bg="#3a2208",
    green="#38d27a", red="#ff5a5a", yellow="#ffc247",
)
FONT = "Segoe UI" if IS_WIN else "DejaVu Sans"
FONT_B = "Segoe UI Semibold" if IS_WIN else "DejaVu Sans"

QUALITY_LABELS = [v[0] for v in QUALITIES.values()]
LIMITS = [("Tất cả", 0), ("10 video mới nhất", 10), ("20 video mới nhất", 20), ("50 video mới nhất", 50),
          ("100 video mới nhất", 100), ("200 video mới nhất", 200), ("500 video mới nhất", 500)]
FILTERS = [("all", "Tất cả"), ("running", "Đang tải"), ("queued", "Đang chờ"), ("done", "Hoàn tất"), ("error", "Lỗi")]


def quality_key(label):
    return next((k for k, v in QUALITIES.items() if v[0] == label), "best")


def open_path(path):
    if not path:
        return
    if IS_WIN:
        os.startfile(path)  # noqa
    else:
        subprocess.Popen(["xdg-open", path])


def reveal_file(path):
    if IS_WIN and path and os.path.exists(path):
        subprocess.Popen(["explorer", "/select,", os.path.normpath(path)])
    else:
        open_path(os.path.dirname(path) if path else "")


def get_autostart() -> bool:
    if not IS_WIN:
        return False
    import winreg
    try:
        key = winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Run")
        try:
            winreg.QueryValueEx(key, APP_NAME)
            return True
        finally:
            winreg.CloseKey(key)
    except OSError:
        return False


def set_autostart(enabled: bool):
    if not IS_WIN:
        return
    import winreg
    key = winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Run", 0,
                         winreg.KEY_SET_VALUE)
    try:
        if enabled:
            if getattr(sys, "frozen", False):
                cmd = f'"{sys.executable}" --minimized'
            else:
                cmd = f'"{sys.executable}" "{os.path.abspath(__file__)}" --minimized'
            winreg.SetValueEx(key, APP_NAME, 0, winreg.REG_SZ, cmd)
        else:
            try:
                winreg.DeleteValue(key, APP_NAME)
            except FileNotFoundError:
                pass
    finally:
        winreg.CloseKey(key)


def extension_dir():
    for d in (os.path.join(core.app_dir(), "extension"), os.path.join(core.app_dir(), "..", "extension")):
        if os.path.isdir(d):
            return os.path.abspath(d)
    return ""


def progress_text(j: core.Job):
    if j.state == "done":
        return "▰▰▰▰▰▰▰▰▰▰ 100%"
    if j.state != "running":
        return ""
    n = int(round(j.percent / 10))
    return "▰" * n + "▱" * (10 - n) + f" {j.percent:.0f}%"


# ------------------------------------------------------------------ widgets
class Btn(tk.Label):
    """Nút phẳng có hiệu ứng hover. kind: primary | ghost | danger | link"""

    STY = {
        "primary": (C["orange"], "#111111", C["orange_h"]),
        "ghost": (C["card2"], C["text"], C["border"]),
        "danger": (C["card2"], C["red"], C["border"]),
        "link": (None, C["orange"], None),
    }

    def __init__(self, master, text, command=None, kind="ghost", px=14, py=7, font=None, **kw):
        bg, fg, hov = self.STY[kind]
        bg = bg or master.cget("bg")
        super().__init__(master, text=text, bg=bg, fg=fg, padx=px, pady=py, cursor="hand2",
                         font=font or (FONT_B, 10), **kw)
        self._bg, self._hov, self._cmd, self._enabled = bg, hov or bg, command, True
        self.bind("<Enter>", lambda e: self._enabled and self.config(bg=self._hov))
        self.bind("<Leave>", lambda e: self.config(bg=self._bg))
        self.bind("<Button-1>", self._click)

    def _click(self, _e):
        if self._enabled and self._cmd:
            self._cmd()

    def set(self, text=None, enabled=None, kind=None):
        if text is not None:
            self.config(text=text)
        if kind:
            bg, fg, hov = self.STY[kind]
            self._bg, self._hov = bg, hov
            self.config(bg=bg, fg=fg)
        if enabled is not None:
            self._enabled = enabled
            self.config(cursor="hand2" if enabled else "arrow")


class Field(tk.Frame):
    """Ô nhập có viền cam khi focus + chữ gợi ý."""

    def __init__(self, master, placeholder="", width=40, font_size=11):
        super().__init__(master, bg=C["card"], highlightthickness=1, highlightbackground=C["border"],
                         highlightcolor=C["orange"])
        self.var = tk.StringVar()
        self.ph = placeholder
        self.e = tk.Entry(self, textvariable=self.var, bg=C["card"], fg=C["text"], insertbackground=C["orange"],
                          relief="flat", bd=0, font=(FONT, font_size), width=width,
                          selectbackground=C["orange_d"], selectforeground="#fff",
                          highlightthickness=0)
        self.e.pack(fill="both", expand=True, padx=10, pady=8)
        self._ph_on = False
        self._show_ph()
        self.e.bind("<FocusIn>", self._focus_in)
        self.e.bind("<FocusOut>", lambda e: (self.config(highlightbackground=C["border"]), self._show_ph()))

    def _focus_in(self, _e):
        self.config(highlightbackground=C["orange"])
        if self._ph_on:
            self.var.set("")
            self.e.config(fg=C["text"])
            self._ph_on = False

    def _show_ph(self):
        if not self.var.get() and self.ph:
            self._ph_on = True
            self.var.set(self.ph)
            self.e.config(fg=C["mute"])

    def get(self):
        return "" if self._ph_on else self.var.get().strip()

    def set(self, v):
        self._ph_on = False
        self.e.config(fg=C["text"])
        self.var.set(v)
        if not v:
            self._show_ph()


def card(master, **kw):
    return tk.Frame(master, bg=C["card"], highlightthickness=1, highlightbackground=C["border"], **kw)


def label(master, text="", size=10, color="text", bold=False, **kw):
    return tk.Label(master, text=text, bg=kw.pop("bg", master.cget("bg")), fg=C[color],
                    font=(FONT_B if bold else FONT, size), **kw)


def combo(master, values, width=20, value=None):
    cb = ttk.Combobox(master, values=values, state="readonly", width=width, style="Dark.TCombobox",
                      font=(FONT, 10))
    cb.set(value if value is not None else values[0])
    return cb


def toggle(master, text, var, command=None):
    return tk.Checkbutton(master, text=text, variable=var, command=command, bg=master.cget("bg"), fg=C["text"],
                          activebackground=master.cget("bg"), activeforeground=C["orange"], selectcolor=C["card2"],
                          font=(FONT, 10), anchor="w", justify="left", wraplength=360, bd=0, highlightthickness=0,
                          cursor="hand2")


# ------------------------------------------------------------------ app
class App:
    def __init__(self, root: tk.Tk, start_minimized=False):
        self.root = root
        self.cfg = core.Config()
        self.ui_q: queue.Queue = queue.Queue()
        self.manager = core.DownloadManager(self.cfg, on_update=lambda j: self.ui_q.put(("job", j)))
        self.tray = None
        self.quitting = False
        self.filter = "all"
        self.lister = None
        self.ch_items: list[dict] = []
        self.ch_checked: set[int] = set()
        self.ch_name = ""
        self.update_info = None
        self.updating = False

        root.title(f"{APP_NAME} – Tải video")
        root.configure(bg=C["bg"])
        root.geometry("1180x700")
        root.minsize(940, 560)
        self.icon_img = self.logo_img = None
        try:
            self.icon_img = tk.PhotoImage(file=core.resource_path("assets/icon.png"))
            self.logo_img = tk.PhotoImage(file=core.resource_path("assets/logo_56.png"))
            if IS_WIN:
                root.iconbitmap(core.resource_path("assets/icon.ico"))
            else:
                root.iconphoto(True, self.icon_img)
        except Exception:
            pass

        self._style()
        self._build()
        root.protocol("WM_DELETE_WINDOW", self.on_close)

        try:
            self.server = core.start_server(self.manager, on_new_job=lambda j: self.ui_q.put(("new", j)),
                                            on_channel=lambda u: self.ui_q.put(("channel", u)))
            self.listen_ok = True
        except OSError:
            self.server = None
            self.listen_ok = False

        self._setup_tray()
        self.refresh_tools()
        self.show_page("downloads")
        root.after(120, self._poll)
        root.after(700, self.check_tools)
        root.after(4000, self._auto_tasks)
        if start_minimized and self.tray:
            root.withdraw()

    # ------------------------------------------------------------- style
    def _style(self):
        s = ttk.Style()
        s.theme_use("clam")
        s.configure("Dark.Treeview", background=C["card"], fieldbackground=C["card"], foreground=C["text"],
                    rowheight=34, borderwidth=0, font=(FONT, 10))
        s.map("Dark.Treeview", background=[("selected", C["orange_bg"])], foreground=[("selected", "#ffffff")])
        s.configure("Dark.Treeview.Heading", background=C["panel"], foreground=C["sub"], relief="flat",
                    borderwidth=0, font=(FONT_B, 9), padding=(8, 8))
        s.map("Dark.Treeview.Heading", background=[("active", C["card2"])])
        s.layout("Dark.Treeview", [("Dark.Treeview.treearea", {"sticky": "nswe"})])
        s.configure("Dark.Vertical.TScrollbar", troughcolor=C["card"], background=C["border"], bordercolor=C["card"],
                    arrowcolor=C["sub"], lightcolor=C["border"], darkcolor=C["border"], gripcount=0)
        s.map("Dark.Vertical.TScrollbar", background=[("active", C["orange_d"])])
        s.configure("Dark.TCombobox", fieldbackground=C["card2"], background=C["card2"], foreground=C["text"],
                    arrowcolor=C["orange"], bordercolor=C["border"], lightcolor=C["card2"], darkcolor=C["card2"],
                    padding=(8, 6), selectbackground=C["card2"], selectforeground=C["text"])
        s.map("Dark.TCombobox", fieldbackground=[("readonly", C["card2"])], foreground=[("readonly", C["text"])],
              selectbackground=[("readonly", C["card2"])], selectforeground=[("readonly", C["text"])],
              bordercolor=[("focus", C["orange"])])
        self.root.option_add("*TCombobox*Listbox.background", C["card2"])
        self.root.option_add("*TCombobox*Listbox.foreground", C["text"])
        self.root.option_add("*TCombobox*Listbox.selectBackground", C["orange"])
        self.root.option_add("*TCombobox*Listbox.selectForeground", "#111111")
        self.root.option_add("*TCombobox*Listbox.font", (FONT, 10))

    # ------------------------------------------------------------- layout
    def _build(self):
        r = self.root
        # header
        hdr = tk.Frame(r, bg=C["panel"], height=64)
        hdr.pack(fill="x")
        hdr.pack_propagate(False)
        if self.logo_img:
            tk.Label(hdr, image=self.logo_img, bg=C["panel"]).pack(side="left", padx=(16, 8))
        brand = tk.Frame(hdr, bg=C["panel"])
        brand.pack(side="left")
        row = tk.Frame(brand, bg=C["panel"])
        row.pack(anchor="w")
        tk.Label(row, text="Vid", bg=C["panel"], fg=C["text"], font=(FONT_B, 17)).pack(side="left")
        tk.Label(row, text="Catch", bg=C["panel"], fg=C["orange"], font=(FONT_B, 17)).pack(side="left")
        label(brand, "Tải video & cả kênh từ mọi trang web", 9, "sub").pack(anchor="w")
        self.pill = tk.Label(hdr, text="", bg=C["card2"], fg=C["green"], font=(FONT_B, 9), padx=12, pady=5)
        self.pill.pack(side="right", padx=16)
        tk.Frame(r, bg=C["orange"], height=2).pack(fill="x")

        # status bar
        sb = tk.Frame(r, bg=C["panel"], height=28)
        sb.pack(fill="x", side="bottom")
        self.status_var = tk.StringVar()
        tk.Label(sb, textvariable=self.status_var, bg=C["panel"], fg=C["sub"], font=(FONT, 9), anchor="w").pack(
            fill="x", padx=14, pady=5)

        body = tk.Frame(r, bg=C["bg"])
        body.pack(fill="both", expand=True)

        # sidebar
        side = tk.Frame(body, bg=C["panel"], width=210)
        side.pack(side="left", fill="y")
        side.pack_propagate(False)
        label(side, "MENU", 8, "mute", bold=True).pack(anchor="w", padx=20, pady=(18, 6))
        self.nav = {}
        for key, icon, text in (("downloads", "⬇", "Tải xuống"), ("channel", "▤", "Tải cả kênh"),
                                ("settings", "⚙", "Cài đặt")):
            self.nav[key] = self._nav_item(side, key, icon, text)
        label(side, "THỐNG KÊ", 8, "mute", bold=True).pack(anchor="w", padx=20, pady=(26, 6))
        self.stat_lbls = {}
        for key, text, color in (("running", "Đang tải", "orange"), ("queued", "Đang chờ", "yellow"),
                                 ("done", "Hoàn tất", "green"), ("error", "Lỗi", "red")):
            f = tk.Frame(side, bg=C["panel"])
            f.pack(fill="x", padx=20, pady=3)
            tk.Label(f, text="●", bg=C["panel"], fg=C[color], font=(FONT, 9)).pack(side="left")
            label(f, text, 10, "sub").pack(side="left", padx=6)
            self.stat_lbls[key] = label(f, "0", 10, "text", bold=True)
            self.stat_lbls[key].pack(side="right")
        Btn(side, "📂  Mở thư mục video", lambda: open_path(self.cfg["download_dir"]), "ghost").pack(
            side="bottom", fill="x", padx=16, pady=16)

        # pages
        right_col = tk.Frame(body, bg=C["bg"])
        right_col.pack(side="left", fill="both", expand=True)
        self.banner = tk.Frame(right_col, bg=C["orange_bg"], highlightthickness=1, highlightbackground=C["orange_d"])
        self.banner_lbl = tk.Label(self.banner, text="", bg=C["orange_bg"], fg=C["text"], font=(FONT_B, 10),
                                   anchor="w")
        self.banner_lbl.pack(side="left", padx=(16, 8), pady=10)
        self.banner_close = Btn(self.banner, "Để sau", self.dismiss_update, "ghost", py=5)
        self.banner_close.pack(side="right", padx=(6, 12))
        self.banner_btn = Btn(self.banner, "⬆  Cập nhật ngay", self.install_update, "primary", py=5)
        self.banner_btn.pack(side="right")
        self.banner_notes = Btn(self.banner, "Xem thay đổi", lambda: self.update_info and webbrowser.open(
            self.update_info["page"]), "link", py=5)
        self.banner_notes.pack(side="right", padx=6)
        self.pages_host = tk.Frame(right_col, bg=C["bg"])
        self.pages_host.pack(side="top", fill="both", expand=True)
        self.pages = {
            "downloads": self._page_downloads(self.pages_host),
            "channel": self._page_channel(self.pages_host),
            "settings": self._page_settings(self.pages_host),
        }


    def _nav_item(self, parent, key, icon, text):
        f = tk.Frame(parent, bg=C["panel"], cursor="hand2")
        f.pack(fill="x", pady=1)
        bar = tk.Frame(f, bg=C["panel"], width=4)
        bar.pack(side="left", fill="y")
        ic = tk.Label(f, text=icon, bg=C["panel"], fg=C["sub"], font=(FONT, 13), width=2)
        ic.pack(side="left", padx=(14, 6), pady=9)
        tx = tk.Label(f, text=text, bg=C["panel"], fg=C["text"], font=(FONT_B, 10), anchor="w")
        tx.pack(side="left", fill="x", expand=True)
        widgets = (f, ic, tx)
        for w in widgets:
            w.bind("<Button-1>", lambda e, k=key: self.show_page(k))
            w.bind("<Enter>", lambda e, k=key: self._nav_hover(k, True))
            w.bind("<Leave>", lambda e, k=key: self._nav_hover(k, False))
        return {"frame": f, "bar": bar, "icon": ic, "text": tx}

    def _nav_hover(self, key, on):
        if key == getattr(self, "current_page", None):
            return
        bg = C["card"] if on else C["panel"]
        for w in ("frame", "icon", "text"):
            self.nav[key][w].config(bg=bg)

    def show_page(self, key):
        self.current_page = key
        for k, n in self.nav.items():
            active = k == key
            bg = C["card"] if active else C["panel"]
            n["frame"].config(bg=bg)
            n["bar"].config(bg=C["orange"] if active else C["panel"])
            n["icon"].config(bg=bg, fg=C["orange"] if active else C["sub"])
            n["text"].config(bg=bg, fg=C["orange"] if active else C["text"])
        for k, p in self.pages.items():
            p.pack_forget()
        self.pages[key].pack(fill="both", expand=True, padx=22, pady=18)

    # ------------------------------------------------------------- page: downloads
    def _page_downloads(self, host):
        p = tk.Frame(host, bg=C["bg"])
        label(p, "Tải xuống", 16, bold=True).pack(anchor="w")
        label(p, "Dán link video, hoặc rê chuột lên video trong trình duyệt rồi bấm nút “Tải video”.", 10,
              "sub").pack(anchor="w", pady=(2, 12))

        box = card(p)
        box.pack(fill="x")
        inner = tk.Frame(box, bg=C["card"])
        inner.pack(fill="x", padx=14, pady=14)
        self.url_field = Field(inner, "Dán link video YouTube, TikTok, Facebook, Instagram…")
        self.url_field.pack(side="left", fill="x", expand=True)
        self.url_field.e.bind("<Return>", lambda e: self.add_manual())
        Btn(inner, "Dán", self.paste, "ghost").pack(side="left", padx=(8, 0))
        self.q_combo = combo(inner, QUALITY_LABELS, 18, QUALITIES[self.cfg["quality"]][0])
        self.q_combo.pack(side="left", padx=8)
        self.q_combo.bind("<<ComboboxSelected>>", lambda e: self._save_quality(self.q_combo))
        Btn(inner, "⬇  Tải video", self.add_manual, "primary", px=18).pack(side="left")

        # filter chips + actions
        bar = tk.Frame(p, bg=C["bg"])
        bar.pack(fill="x", pady=(16, 8))
        self.chips = {}
        for key, text in FILTERS:
            b = tk.Label(bar, text=text, bg=C["card"], fg=C["sub"], font=(FONT_B, 9), padx=12, pady=5,
                         cursor="hand2")
            b.pack(side="left", padx=(0, 6))
            b.bind("<Button-1>", lambda e, k=key: self.set_filter(k))
            self.chips[key] = (b, text)
        Btn(bar, "Xóa mục đã xong", self.clear_done, "ghost", py=5).pack(side="right")

        act = tk.Frame(p, bg=C["bg"])
        act.pack(fill="x", pady=(10, 0), side="bottom")

        # list
        lst = card(p)
        lst.pack(fill="both", expand=True)
        cols = ("title", "group", "status", "prog", "speed", "eta", "size")
        self.tree = ttk.Treeview(lst, columns=cols, show="headings", selectmode="extended", style="Dark.Treeview")
        for c, t, w, a, st in (("title", "TÊN VIDEO", 330, "w", True), ("group", "KÊNH", 130, "w", False),
                               ("status", "TRẠNG THÁI", 140, "w", False), ("prog", "TIẾN ĐỘ", 165, "w", False),
                               ("speed", "TỐC ĐỘ", 90, "e", False), ("eta", "CÒN LẠI", 70, "e", False),
                               ("size", "DUNG LƯỢNG", 95, "e", False)):
            self.tree.heading(c, text=t, anchor=a)
            self.tree.column(c, width=w, minwidth=50, anchor=a, stretch=st)
        vs = ttk.Scrollbar(lst, orient="vertical", command=self.tree.yview, style="Dark.Vertical.TScrollbar")
        self.tree.configure(yscrollcommand=vs.set)
        vs.pack(side="right", fill="y")
        self.tree.pack(side="left", fill="both", expand=True)
        for tag, color in (("done", C["green"]), ("error", C["red"]), ("cancelled", C["mute"]),
                           ("running", C["orange"]), ("queued", C["yellow"]), ("skipped", C["sub"])):
            self.tree.tag_configure(tag, foreground=color)
        self.tree.tag_configure("odd", background=C["card"])
        self.tree.bind("<Double-1>", lambda e: self.open_selected())
        self.tree.bind("<Button-3>", self.context_menu)
        self.tree.bind("<Delete>", lambda e: self.remove_selected())
        self.empty_lbl = tk.Label(lst, text="Chưa có video nào.\n\nRê chuột lên video trong Chrome / Cốc Cốc và bấm "
                                            "“⬇ Tải video”,\nhoặc dán link vào ô phía trên.",
                                  bg=C["card"], fg=C["mute"], font=(FONT, 11), justify="center")

        self.menu = tk.Menu(self.root, tearoff=0, bg=C["card2"], fg=C["text"], activebackground=C["orange"],
                            activeforeground="#111", bd=0, font=(FONT, 10))
        for text, cmd in (("Mở video", self.open_selected), ("Mở thư mục chứa file", self.reveal_selected),
                          (None, None), ("Hủy tải", self.cancel_selected), ("Thử lại", self.retry_selected),
                          ("Copy link gốc", self.copy_source), ("Xem lỗi", self.show_error), (None, None),
                          ("Xóa khỏi danh sách", self.remove_selected)):
            if text:
                self.menu.add_command(label=text, command=cmd)
            else:
                self.menu.add_separator()

        for text, cmd, kind in (("▶  Mở video", self.open_selected, "ghost"),
                                ("📂  Mở thư mục", self.reveal_selected, "ghost"),
                                ("↻  Thử lại", self.retry_selected, "ghost"),
                                ("■  Hủy", self.cancel_selected, "danger"),
                                ("✕  Xóa khỏi danh sách", self.remove_selected, "ghost")):
            Btn(act, text, cmd, kind, py=6).pack(side="left", padx=(0, 6))
        Btn(act, "Hủy tất cả", self.cancel_all, "danger", py=6).pack(side="right")
        self._update_chips()
        return p

    # ------------------------------------------------------------- page: channel
    def _page_channel(self, host):
        p = tk.Frame(host, bg=C["bg"])
        label(p, "Tải cả kênh / playlist", 16, bold=True).pack(anchor="w")
        label(p, "Kênh / playlist YouTube, TikTok @tênkênh, Bilibili, Vimeo, SoundCloud… "
                 "Video đã tải rồi sẽ tự bỏ qua ở lần sau.", 10, "sub", wraplength=820, justify="left").pack(
            anchor="w", pady=(2, 12))

        box = card(p)
        box.pack(fill="x")
        r1 = tk.Frame(box, bg=C["card"])
        r1.pack(fill="x", padx=14, pady=(14, 8))
        self.ch_field = Field(r1, "Link kênh hoặc playlist, ví dụ: https://www.youtube.com/@tenkenh")
        self.ch_field.pack(side="left", fill="x", expand=True)
        self.ch_field.e.bind("<Return>", lambda e: self.channel_fetch())
        Btn(r1, "Dán", lambda: self._paste_into(self.ch_field), "ghost").pack(side="left", padx=(8, 0))
        r2 = tk.Frame(box, bg=C["card"])
        r2.pack(fill="x", padx=14, pady=(0, 14))
        label(r2, "Loại video (YouTube):", 10, "sub").pack(side="left")
        self.ch_kind = combo(r2, list(core.CHANNEL_KINDS.values()), 26)
        self.ch_kind.pack(side="left", padx=(6, 16))
        label(r2, "Số lượng:", 10, "sub").pack(side="left")
        self.ch_limit = combo(r2, [x[0] for x in LIMITS], 18)
        self.ch_limit.pack(side="left", padx=6)
        self.ch_btn = Btn(r2, "🔍  Lấy danh sách video", self.channel_fetch, "primary", px=18)
        self.ch_btn.pack(side="right")

        info = tk.Frame(p, bg=C["bg"])
        info.pack(fill="x", pady=(16, 8))
        self.ch_info = label(info, "Chưa có danh sách.", 10, "sub")
        self.ch_info.pack(side="left")
        Btn(info, "Bỏ chọn", lambda: self.ch_select(False), "ghost", py=5).pack(side="right")
        Btn(info, "Chọn tất cả", lambda: self.ch_select(True), "ghost", py=5).pack(side="right", padx=6)
        self.ch_search = Field(info, "Lọc theo tên…", width=22, font_size=10)
        self.ch_search.pack(side="right", padx=6)
        self.ch_search.var.trace_add("write", lambda *a: self.ch_render())

        bot = tk.Frame(p, bg=C["bg"])
        bot.pack(fill="x", pady=(10, 0), side="bottom")

        lst = card(p)
        lst.pack(fill="both", expand=True)
        cols = ("chk", "no", "title", "kind", "dur", "views", "date")
        self.ch_tree = ttk.Treeview(lst, columns=cols, show="headings", selectmode="extended", style="Dark.Treeview")
        for c, t, w, a, st in (("chk", "✔", 44, "center", False), ("no", "#", 50, "e", False),
                               ("title", "TIÊU ĐỀ", 420, "w", True), ("kind", "LOẠI", 70, "w", False),
                               ("dur", "THỜI LƯỢNG", 95, "e", False), ("views", "LƯỢT XEM", 90, "e", False),
                               ("date", "NGÀY ĐĂNG", 100, "e", False)):
            self.ch_tree.heading(c, text=t, anchor=a)
            self.ch_tree.column(c, width=w, minwidth=40, anchor=a, stretch=st)
        self.ch_tree.tag_configure("on", foreground=C["text"])
        self.ch_tree.tag_configure("off", foreground=C["mute"])
        vs = ttk.Scrollbar(lst, orient="vertical", command=self.ch_tree.yview, style="Dark.Vertical.TScrollbar")
        self.ch_tree.configure(yscrollcommand=vs.set)
        vs.pack(side="right", fill="y")
        self.ch_tree.pack(side="left", fill="both", expand=True)
        self.ch_tree.bind("<Button-1>", self._ch_click)
        self.ch_tree.bind("<space>", lambda e: self._ch_toggle_selected())
        self.ch_tree.bind("<Double-1>", self._ch_open)
        self.ch_empty = tk.Label(lst, text="Dán link kênh rồi bấm “Lấy danh sách video”.\n"
                                           "Bấm vào ô ✔ để chọn / bỏ chọn từng video.",
                                 bg=C["card"], fg=C["mute"], font=(FONT, 11), justify="center")
        self.ch_empty.place(relx=0.5, rely=0.45, anchor="center")

        label(bot, "Chất lượng:", 10, "sub").pack(side="left")
        self.ch_quality = combo(bot, QUALITY_LABELS, 18, QUALITIES[self.cfg["quality"]][0])
        self.ch_quality.pack(side="left", padx=6)
        self.ch_dest = label(bot, "", 9, "mute")
        self.ch_dest.pack(side="left", padx=10)
        self.ch_dl_btn = Btn(bot, "⬇  Tải 0 video đã chọn", self.channel_download, "primary", px=18)
        self.ch_dl_btn.pack(side="right")
        return p

    # ------------------------------------------------------------- page: settings
    def _page_settings(self, host):
        p = tk.Frame(host, bg=C["bg"])
        label(p, "Cài đặt", 16, bold=True).pack(anchor="w", pady=(0, 12))
        # vùng cuộn (Cài đặt dài hơn cửa sổ nhỏ)
        wrap = tk.Frame(p, bg=C["bg"])
        wrap.pack(fill="both", expand=True)
        cv = tk.Canvas(wrap, bg=C["bg"], highlightthickness=0, bd=0)
        sb = ttk.Scrollbar(wrap, orient="vertical", command=cv.yview, style="Dark.Vertical.TScrollbar")
        cv.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        cv.pack(side="left", fill="both", expand=True)
        cols = tk.Frame(cv, bg=C["bg"])
        win = cv.create_window(0, 0, window=cols, anchor="nw")
        cols.bind("<Configure>", lambda e: cv.configure(scrollregion=cv.bbox("all")))
        cv.bind("<Configure>", lambda e: cv.itemconfigure(win, width=e.width - 4))

        def wheel(e):
            if cv.bbox("all") and cv.bbox("all")[3] > cv.winfo_height():
                cv.yview_scroll(-1 if (getattr(e, "delta", 0) > 0 or getattr(e, "num", 0) == 4) else 1, "units")
        for w in (cv, cols):
            w.bind("<Enter>", lambda e: (cv.bind_all("<MouseWheel>", wheel), cv.bind_all("<Button-4>", wheel),
                                         cv.bind_all("<Button-5>", wheel)))
            w.bind("<Leave>", lambda e: (cv.unbind_all("<MouseWheel>"), cv.unbind_all("<Button-4>"),
                                         cv.unbind_all("<Button-5>")))
        cols.columnconfigure(0, weight=1, uniform="c")
        cols.columnconfigure(1, weight=1, uniform="c")
        left = tk.Frame(cols, bg=C["bg"])
        left.grid(row=0, column=0, sticky="nsew", padx=(0, 6))
        right = tk.Frame(cols, bg=C["bg"])
        right.grid(row=0, column=1, sticky="nsew", padx=(6, 0))
        holder = {"col": left}

        def section(title, sub=""):
            c = card(holder["col"])
            c.pack(fill="x", pady=(0, 12))
            inner = tk.Frame(c, bg=C["card"])
            inner.pack(fill="x", padx=16, pady=14)
            label(inner, title, 11, bold=True, bg=C["card"]).pack(anchor="w")
            if sub:
                label(inner, sub, 9, "sub", bg=C["card"], wraplength=380, justify="left").pack(anchor="w", pady=(2, 8))
            return inner

        s = section("Thư mục lưu video", "Video tải lẻ lưu thẳng vào đây; tải cả kênh sẽ tạo thư mục con theo tên kênh.")
        row = tk.Frame(s, bg=C["card"])
        row.pack(fill="x")
        self.dir_var = tk.StringVar(value=self.cfg["download_dir"])
        tk.Label(row, textvariable=self.dir_var, bg=C["card2"], fg=C["text"], font=(FONT, 9), anchor="w",
                 padx=10, pady=7, width=10).pack(side="left", fill="x", expand=True)
        Btn(row, "Đổi…", self.choose_dir, "ghost").pack(side="left", padx=(8, 0))
        Btn(row, "Mở", lambda: open_path(self.cfg["download_dir"]), "ghost").pack(side="left", padx=(6, 0))

        s = section("Tải xuống")
        grid = tk.Frame(s, bg=C["card"])
        grid.pack(fill="x", pady=(6, 0))
        label(grid, "Chất lượng mặc định", 10, "sub", bg=C["card"]).grid(row=0, column=0, sticky="w", pady=4)
        self.set_quality = combo(grid, QUALITY_LABELS, 22, QUALITIES[self.cfg["quality"]][0])
        self.set_quality.grid(row=0, column=1, sticky="w", padx=12)
        self.set_quality.bind("<<ComboboxSelected>>", lambda e: self._save_quality(self.set_quality))
        label(grid, "Số video tải cùng lúc", 10, "sub", bg=C["card"]).grid(row=1, column=0, sticky="w", pady=4)
        self.set_conc = combo(grid, [str(i) for i in range(1, 9)], 6, str(self.cfg["max_concurrent"]))
        self.set_conc.grid(row=1, column=1, sticky="w", padx=12)
        self.set_conc.bind("<<ComboboxSelected>>", lambda e: self._save_conc())

        s = section("Hành vi")
        self.auto_var = tk.BooleanVar(value=get_autostart())
        self.shownew_var = tk.BooleanVar(value=bool(self.cfg["show_on_new"]))
        self.tray_var = tk.BooleanVar(value=bool(self.cfg["minimize_to_tray"]))
        if IS_WIN:
            toggle(s, "  Khởi động cùng Windows (để nút tải trên trình duyệt luôn hoạt động)", self.auto_var,
                   self.toggle_autostart).pack(anchor="w", pady=2)
        toggle(s, "  Hiện cửa sổ VidCatch khi có video mới được gửi từ trình duyệt", self.shownew_var,
               lambda: self.cfg.__setitem__("show_on_new", self.shownew_var.get())).pack(anchor="w", pady=2)
        toggle(s, "  Bấm X thì thu xuống khay hệ thống thay vì thoát", self.tray_var,
               lambda: self.cfg.__setitem__("minimize_to_tray", self.tray_var.get())).pack(anchor="w", pady=2)

        holder["col"] = right
        s = section("Công cụ tải", "yt-dlp được cập nhật gần như mỗi tuần. Khi tải lỗi, hãy cập nhật trước khi thử lại.")
        row = tk.Frame(s, bg=C["card"])
        row.pack(fill="x")
        self.tools_lbl = label(row, "Đang kiểm tra…", 10, "text", bg=C["card"])
        self.tools_lbl.pack(anchor="w")
        ch = tk.Frame(s, bg=C["card"])
        ch.pack(fill="x", pady=(10, 0))
        label(ch, "Phiên bản yt-dlp", 10, "sub", bg=C["card"]).pack(side="left")
        self.chan_labels = {"stable": "Ổn định", "nightly": "Nightly – sửa lỗi trang web nhanh hơn"}
        self.set_chan = combo(ch, list(self.chan_labels.values()), 34,
                              self.chan_labels.get(self.cfg["ytdlp_channel"], "Ổn định"))
        self.set_chan.pack(side="left", padx=10)
        self.set_chan.bind("<<ComboboxSelected>>", lambda e: self.cfg.__setitem__(
            "ytdlp_channel", next(k for k, v in self.chan_labels.items() if v == self.set_chan.get())))
        Btn(s, "↻  Cập nhật công cụ", self.update_tools, "primary").pack(anchor="w", pady=(10, 0))

        holder["col"] = left
        s = section("Cập nhật", "VidCatch tự kiểm tra bản mới trên GitHub; yt-dlp tự cập nhật mỗi ngày để "
                                 "theo kịp các trang web thay đổi.")
        self.autoupd_var = tk.BooleanVar(value=bool(self.cfg["auto_check_update"]))
        self.autoytdlp_var = tk.BooleanVar(value=bool(self.cfg["auto_update_ytdlp"]))
        toggle(s, "  Tự động kiểm tra phiên bản VidCatch mới", self.autoupd_var,
               lambda: self.cfg.__setitem__("auto_check_update", self.autoupd_var.get())).pack(anchor="w", pady=2)
        toggle(s, "  Tự động cập nhật yt-dlp mỗi ngày", self.autoytdlp_var,
               lambda: self.cfg.__setitem__("auto_update_ytdlp", self.autoytdlp_var.get())).pack(anchor="w", pady=2)
        row = tk.Frame(s, bg=C["card"])
        row.pack(fill="x", pady=(8, 0))
        self.ver_lbl = label(row, f"Đang dùng v{VERSION}", 10, "text", bg=C["card"])
        self.ver_lbl.pack(side="left")
        Btn(row, "Kiểm tra cập nhật", lambda: self.check_update(manual=True), "ghost").pack(side="right")

        holder["col"] = right
        s = section("Tiện ích trình duyệt", "Cài 1 lần: mở chrome://extensions → bật Developer mode → Load unpacked "
                                            "→ chọn thư mục bên dưới. Sau khi cập nhật app, bấm ↻ Reload ở tiện ích.")
        row = tk.Frame(s, bg=C["card"])
        row.pack(fill="x")
        ext = extension_dir() or "(không tìm thấy)"
        tk.Label(row, text=ext, bg=C["card2"], fg=C["text"], font=(FONT, 9), anchor="w", padx=10, pady=7,
                 wraplength=420, justify="left").pack(fill="x")
        row2 = tk.Frame(s, bg=C["card"])
        row2.pack(fill="x", pady=(8, 0))
        Btn(row2, "Copy đường dẫn", lambda: self._copy(ext), "ghost").pack(side="left")
        Btn(row2, "Mở thư mục", lambda: open_path(extension_dir()), "ghost").pack(side="left", padx=(6, 0))

        label(right, f"{APP_NAME} v{VERSION}  •  cổng {PORT}", 9, "mute").pack(anchor="w", pady=(4, 0))
        return p

    # ------------------------------------------------------------- tray / window
    def _setup_tray(self):
        if not pystray or not IS_WIN:
            return
        try:
            img = Image.open(core.resource_path("assets/icon.png"))
            menu = pystray.Menu(
                pystray.MenuItem("Mở VidCatch", lambda: self.ui_q.put(("show", None)), default=True),
                pystray.MenuItem("Mở thư mục video", lambda: open_path(self.cfg["download_dir"])),
                pystray.MenuItem("Thoát", lambda: self.ui_q.put(("quit", None))),
            )
            self.tray = pystray.Icon(APP_NAME, img, f"{APP_NAME} – đang chạy", menu)
            self.tray.run_detached()
        except Exception:
            self.tray = None

    def on_close(self):
        if self.tray and self.cfg["minimize_to_tray"]:
            self.root.withdraw()
            try:
                self.tray.notify("VidCatch vẫn chạy ở khay hệ thống để nhận lệnh tải từ trình duyệt.", APP_NAME)
            except Exception:
                pass
        else:
            self.quit()

    def show(self):
        self.root.deiconify()
        self.root.lift()
        self.root.attributes("-topmost", True)
        self.root.after(300, lambda: self.root.attributes("-topmost", False))

    def quit(self, force=False):
        running = [j for j in self.manager.jobs.values() if j.state in ("running", "queued")]
        if running and not force and not messagebox.askyesno(APP_NAME, f"Còn {len(running)} video đang tải/chờ. Thoát và hủy?"):
            return
        self.quitting = True
        for j in running:
            self.manager.cancel(j.id)
        if self.lister:
            self.lister.stop()
        if self.tray:
            try:
                self.tray.stop()
            except Exception:
                pass
        if self.server:
            self.server.shutdown()
        self.root.destroy()

    # ------------------------------------------------------------- event loop
    def _poll(self):
        changed = {}
        try:
            for _ in range(2000):
                kind, obj = self.ui_q.get_nowait()
                if kind == "job":
                    changed[obj.id] = obj
                elif kind == "new":
                    if self.cfg["show_on_new"]:
                        self.show()
                    self.show_page("downloads")
                elif kind == "channel":
                    self.show()
                    self.show_page("channel")
                    self.ch_field.set(obj)
                    self.channel_fetch()
                elif kind == "ch_entry":
                    self._ch_add(obj)
                elif kind == "ch_done":
                    self._ch_done(*obj)
                elif kind == "show":
                    self.show()
                elif kind == "quit":
                    self.quit()
                    return
                elif kind == "status":
                    self.status_var.set(obj)
                elif kind == "tools":
                    self.tools_lbl.config(text=obj)
                elif kind == "refresh":
                    self.refresh_tools()
                elif kind == "info":
                    messagebox.showinfo(APP_NAME, obj)
                elif kind == "update":
                    self._on_update_found(*obj)
                elif kind == "update_progress":
                    self.banner_btn.set(obj, enabled=False)
                elif kind == "update_ready":
                    core.run_installer(obj)
                    self.quit(force=True)
                    return
                elif kind == "update_failed":
                    self.updating = False
                    self.banner_btn.set("⬆  Cập nhật ngay", enabled=True)
                    messagebox.showerror(APP_NAME, f"Không cập nhật được:\n{obj}")
        except queue.Empty:
            pass
        if changed:
            for j in changed.values():
                self.render_job(j)
            self._update_chips()
        if not self.quitting:
            self.root.after(150, self._poll)

    # ------------------------------------------------------------- downloads logic
    def _match(self, j):
        if self.filter == "all":
            return True
        if self.filter == "error":
            return j.state in ("error", "cancelled")
        return j.state == self.filter

    def render_job(self, j: core.Job):
        if j.id not in self.manager.jobs:
            return
        tag = "skipped" if j.skipped else j.state
        vals = (j.title, j.group, j.status, progress_text(j), j.speed, j.eta, j.size)
        if not self._match(j):
            if self.tree.exists(j.id):
                self.tree.delete(j.id)
            return
        if self.tree.exists(j.id):
            self.tree.item(j.id, values=vals, tags=(tag,))
        else:
            self.tree.insert("", 0, iid=j.id, values=vals, tags=(tag,))

    def set_filter(self, key):
        self.filter = key
        self.tree.delete(*self.tree.get_children())
        for jid in self.manager.order:
            j = self.manager.jobs.get(jid)
            if j:
                self.render_job(j)
        self._update_chips()

    def _update_chips(self):
        counts = {"all": 0, "running": 0, "queued": 0, "done": 0, "error": 0}
        for j in self.manager.jobs.values():
            counts["all"] += 1
            k = "error" if j.state in ("error", "cancelled") else j.state
            counts[k] = counts.get(k, 0) + 1
        for key, (w, text) in self.chips.items():
            active = key == self.filter
            w.config(text=f"{text}  {counts[key]}", bg=C["orange"] if active else C["card"],
                     fg="#111111" if active else C["sub"])
        for key, w in self.stat_lbls.items():
            w.config(text=str(counts[key]))
        if counts["all"]:
            self.empty_lbl.place_forget()
        else:
            self.empty_lbl.place(relx=0.5, rely=0.45, anchor="center")
        n = counts["running"] + counts["queued"]
        self.root.title(f"{APP_NAME} – đang tải {n} video" if n else f"{APP_NAME} – Tải video")

    def _save_quality(self, cb):
        self.cfg["quality"] = quality_key(cb.get())
        for other in (self.q_combo, self.set_quality):
            other.set(cb.get())

    def _save_conc(self):
        n = int(self.set_conc.get())
        self.cfg["max_concurrent"] = n
        self.manager.set_concurrency(n)

    def add_manual(self):
        url = self.url_field.get()
        if not core.is_http(url):
            messagebox.showwarning(APP_NAME, "Hãy dán một link bắt đầu bằng http:// hoặc https://")
            return
        if core.is_youtube_channel(url) or "list=" in url:
            if messagebox.askyesno(APP_NAME, "Đây là link kênh/playlist. Chuyển sang mục “Tải cả kênh” để chọn video?"):
                self.show_page("channel")
                self.ch_field.set(url)
                self.url_field.set("")
                self.channel_fetch()
                return
        self.manager.add([url], quality_key(self.q_combo.get()), source=url)
        self.url_field.set("")

    def _paste_into(self, field):
        try:
            field.set(self.root.clipboard_get().strip())
        except tk.TclError:
            pass

    def paste(self):
        self._paste_into(self.url_field)

    def _copy(self, text):
        self.root.clipboard_clear()
        self.root.clipboard_append(text)
        self.status_var.set("Đã copy: " + text)

    def selected(self):
        return [self.manager.jobs[i] for i in self.tree.selection() if i in self.manager.jobs]

    def context_menu(self, e):
        row = self.tree.identify_row(e.y)
        if row and row not in self.tree.selection():
            self.tree.selection_set(row)
        if self.selected():
            self.menu.tk_popup(e.x_root, e.y_root)

    def open_selected(self):
        for j in self.selected()[:1]:
            if j.filepath and os.path.exists(j.filepath):
                open_path(j.filepath)
            elif j.state == "error":
                self.show_error()

    def reveal_selected(self):
        sel = self.selected()
        if not sel:
            return open_path(self.cfg["download_dir"])
        j = sel[0]
        if j.filepath:
            reveal_file(j.filepath)
        else:
            open_path(os.path.join(self.cfg["download_dir"], j.subdir) if j.subdir else self.cfg["download_dir"])

    def cancel_selected(self):
        for j in self.selected():
            self.manager.cancel(j.id)

    def cancel_all(self):
        active = [j for j in self.manager.jobs.values() if j.state in ("running", "queued")]
        if active and messagebox.askyesno(APP_NAME, f"Hủy {len(active)} video đang tải/chờ?"):
            for j in active:
                self.manager.cancel(j.id)

    def retry_selected(self):
        for j in self.selected():
            self.manager.retry(j.id)

    def remove_selected(self):
        for j in self.selected():
            self.manager.remove(j.id)
            if self.tree.exists(j.id):
                self.tree.delete(j.id)
        self._update_chips()

    def clear_done(self):
        for j in list(self.manager.jobs.values()):
            if j.state in ("done", "cancelled", "error"):
                self.manager.remove(j.id)
                if self.tree.exists(j.id):
                    self.tree.delete(j.id)
        self._update_chips()

    def copy_source(self):
        for j in self.selected()[:1]:
            self._copy(j.source)

    def show_error(self):
        for j in self.selected()[:1]:
            if j.error:
                self._error_dialog(j)

    def _error_dialog(self, j):
        d = tk.Toplevel(self.root, bg=C["panel"])
        d.title(f"{APP_NAME} – Không tải được")
        d.transient(self.root)
        d.geometry("640x440")
        d.minsize(480, 320)
        try:
            if IS_WIN:
                d.iconbitmap(core.resource_path("assets/icon.ico"))
        except Exception:
            pass
        tk.Frame(d, bg=C["red"], height=3).pack(fill="x")
        head = tk.Frame(d, bg=C["panel"])
        head.pack(fill="x", padx=18, pady=(14, 6))
        label(head, "✕  " + (j.status or "Lỗi"), 13, "red", bold=True).pack(anchor="w")
        label(head, j.title, 10, "sub", wraplength=580, justify="left").pack(anchor="w", pady=(4, 0))
        btns = tk.Frame(d, bg=C["panel"])
        btns.pack(fill="x", side="bottom", padx=18, pady=14)
        box = tk.Frame(d, bg=C["card"], highlightthickness=1, highlightbackground=C["border"])
        box.pack(fill="both", expand=True, padx=18)
        txt = tk.Text(box, bg=C["card"], fg=C["text"], font=(FONT, 10), wrap="word", relief="flat", bd=0,
                      padx=12, pady=10, highlightthickness=0, insertbackground=C["orange"])
        txt.insert("1.0", j.error)
        txt.config(state="disabled")
        txt.pack(fill="both", expand=True)

        def retry():
            self.manager.retry(j.id)
            d.destroy()

        def settings():
            d.destroy()
            self.show_page("settings")

        Btn(btns, "Đóng", d.destroy, "ghost").pack(side="right")
        Btn(btns, "↻  Thử lại", retry, "primary").pack(side="right", padx=6)
        Btn(btns, "⚙  Mở Cài đặt", settings, "ghost").pack(side="left")
        Btn(btns, "Copy chi tiết lỗi", lambda: self._copy(f"{j.source}\n{j.error}"), "ghost").pack(side="left", padx=6)
        d.bind("<Escape>", lambda e: d.destroy())

    def choose_dir(self):
        d = filedialog.askdirectory(initialdir=self.cfg["download_dir"], title="Chọn thư mục lưu video")
        if d:
            self.cfg["download_dir"] = d
            self.dir_var.set(d)
            self._ch_update_footer()

    def toggle_autostart(self):
        try:
            set_autostart(self.auto_var.get())
            self.cfg["autostart"] = self.auto_var.get()
        except OSError as e:
            messagebox.showerror(APP_NAME, str(e))

    # ------------------------------------------------------------- channel logic
    def channel_fetch(self):
        if self.lister:  # đang lấy -> bấm lần nữa để dừng
            self.lister.stop()
            return
        url = self.ch_field.get()
        if not core.is_http(url):
            messagebox.showwarning(APP_NAME, "Hãy dán link kênh hoặc playlist (bắt đầu bằng https://).")
            return
        kind = next((k for k, v in core.CHANNEL_KINDS.items() if v == self.ch_kind.get()), "videos")
        limit = dict(LIMITS).get(self.ch_limit.get(), 0)
        self.ch_items, self.ch_checked, self.ch_name = [], set(), ""
        self.ch_tree.delete(*self.ch_tree.get_children())
        self.ch_empty.place_forget()
        self.ch_btn.set("■  Dừng", kind="ghost")
        self.ch_info.config(text="Đang lấy danh sách video… (kênh lớn có thể mất 10–60 giây)", fg=C["orange"])
        self.lister = core.ChannelLister(url, kind, limit,
                                         on_entry=lambda e: self.ui_q.put(("ch_entry", e)),
                                         on_done=lambda ok, msg, name: self.ui_q.put(("ch_done", (ok, msg, name))))
        self.lister.start()
        self._ch_update_footer()

    def _ch_add(self, e):
        idx = len(self.ch_items)
        self.ch_items.append(e)
        self.ch_checked.add(idx)
        if self.lister and self.lister.name:
            self.ch_name = self.lister.name
        if self._ch_visible(e):
            self._ch_insert(idx)
        self.ch_info.config(text=f"Đang lấy danh sách… đã tìm thấy {len(self.ch_items)} video", fg=C["orange"])
        self._ch_update_footer()

    def _ch_done(self, ok, msg, name):
        self.lister = None
        self.ch_name = name or self.ch_name
        self.ch_btn.set("🔍  Lấy danh sách video", kind="primary")
        head = f"Kênh: {self.ch_name}  •  " if self.ch_name else ""
        self.ch_info.config(text=head + msg, fg=C["text"] if ok or self.ch_items else C["red"])
        if not self.ch_items:
            self.ch_empty.config(text=msg)
            self.ch_empty.place(relx=0.5, rely=0.45, anchor="center")
        self._ch_update_footer()

    def _ch_visible(self, e):
        q = self.ch_search.get().lower()
        return not q or q in e["title"].lower()

    def _ch_insert(self, idx):
        e = self.ch_items[idx]
        on = idx in self.ch_checked
        self.ch_tree.insert("", "end", iid=str(idx), tags=("on" if on else "off",),
                            values=("☑" if on else "☐", idx + 1, e["title"], e["kind"], e["duration"],
                                    e["views"], e["date"]))

    def ch_render(self):
        if not hasattr(self, "ch_tree"):
            return
        self.ch_tree.delete(*self.ch_tree.get_children())
        for i, e in enumerate(self.ch_items):
            if self._ch_visible(e):
                self._ch_insert(i)

    def _ch_set(self, idx, on):
        if on:
            self.ch_checked.add(idx)
        else:
            self.ch_checked.discard(idx)
        if self.ch_tree.exists(str(idx)):
            self.ch_tree.set(str(idx), "chk", "☑" if on else "☐")
            self.ch_tree.item(str(idx), tags=("on" if on else "off",))

    def _ch_click(self, e):
        if self.ch_tree.identify_region(e.x, e.y) != "cell":
            return
        if self.ch_tree.identify_column(e.x) == "#1":
            row = self.ch_tree.identify_row(e.y)
            if row:
                idx = int(row)
                self._ch_set(idx, idx not in self.ch_checked)
                self._ch_update_footer()
                return "break"

    def _ch_toggle_selected(self):
        rows = [int(r) for r in self.ch_tree.selection()]
        if rows:
            turn_on = any(r not in self.ch_checked for r in rows)
            for r in rows:
                self._ch_set(r, turn_on)
            self._ch_update_footer()
        return "break"

    def _ch_open(self, e):
        row = self.ch_tree.identify_row(e.y)
        if row and self.ch_tree.identify_column(e.x) != "#1":
            webbrowser.open(self.ch_items[int(row)]["url"])

    def ch_select(self, on):
        for iid in self.ch_tree.get_children():  # chỉ áp dụng cho các dòng đang hiển thị (theo bộ lọc)
            self._ch_set(int(iid), on)
        self._ch_update_footer()

    def _ch_update_footer(self):
        n = len(self.ch_checked)
        self.ch_dl_btn.set(f"⬇  Tải {n} video đã chọn", enabled=n > 0)
        folder = core.safe_folder(self.ch_name) if self.ch_name else "<tên kênh>"
        self.ch_dest.config(text=f"Lưu vào: {os.path.join(self.cfg['download_dir'], folder)}")

    def channel_download(self):
        if not self.ch_checked:
            return
        items = [(self.ch_items[i]["url"], self.ch_items[i]["title"]) for i in sorted(self.ch_checked)]
        name = self.ch_name or "Kenh"
        self.manager.add_many(items, quality_key(self.ch_quality.get()), subdir=core.safe_folder(name), group=name)
        self.filter = "all"
        self.show_page("downloads")
        self.set_filter("all")
        self.status_var.set(f"Đã thêm {len(items)} video của “{name}” vào hàng đợi.")

    # ------------------------------------------------------------- auto update
    def _auto_tasks(self):
        """Chạy lúc mở app và mỗi 6 giờ: kiểm tra bản mới + cập nhật yt-dlp."""
        if self.quitting:
            return
        if self.cfg["auto_check_update"]:
            self.check_update(manual=False)
        if core.ytdlp_update_due(self.cfg) and self.manager.ytdlp() and IS_WIN:
            def work():
                try:
                    core.install_ytdlp(None, self.cfg["ytdlp_channel"])
                    self.cfg["last_ytdlp_update"] = time.time()
                    self.ui_q.put(("refresh", None))
                except Exception:
                    pass
            threading.Thread(target=work, daemon=True).start()
        self.root.after(6 * 3600 * 1000, self._auto_tasks)

    def check_update(self, manual=False):
        def work():
            try:
                info = core.check_app_update()
                self.ui_q.put(("update", (info, manual, "")))
            except Exception as e:
                self.ui_q.put(("update", (None, manual, str(e))))
        if manual:
            self.ver_lbl.config(text="Đang kiểm tra…")
        threading.Thread(target=work, daemon=True).start()

    def _on_update_found(self, info, manual, err):
        if manual:
            self.ver_lbl.config(text=f"Đang dùng v{VERSION}")
        if err:
            if manual:
                messagebox.showwarning(APP_NAME, f"Không kiểm tra được cập nhật (mạng hoặc GitHub):\n{err}")
            return
        if not info:
            if manual:
                messagebox.showinfo(APP_NAME, f"Bạn đang dùng bản mới nhất (v{VERSION}).")
            return
        if not manual and info["version"] == self.cfg["skip_version"]:
            return
        self.update_info = info
        size = f" • {info['size'] / 1048576:.0f} MB" if info.get("size") else ""
        self.banner_lbl.config(text=f"🎉  Có phiên bản mới VidCatch v{info['version']}  (đang dùng v{VERSION}{size})")
        self.banner_btn.set("⬆  Cập nhật ngay", enabled=True)
        self.banner.pack(side="top", fill="x", padx=22, pady=(14, 0), before=self.pages_host)
        if self.tray and not manual:
            try:
                self.tray.notify(f"Có bản mới v{info['version']}. Mở VidCatch để cập nhật.", APP_NAME)
            except Exception:
                pass
        if manual:
            self.install_update()

    def dismiss_update(self):
        if self.update_info:
            self.cfg["skip_version"] = self.update_info["version"]
        self.banner.pack_forget()

    def install_update(self):
        info = self.update_info
        if not info or self.updating:
            return
        active = [j for j in self.manager.jobs.values() if j.state in ("running", "queued")]
        msg = f"Cập nhật lên VidCatch v{info['version']}?\n\nApp sẽ tự đóng, cài bản mới rồi mở lại (khoảng 1 phút)."
        if active:
            msg += f"\n\n⚠ Còn {len(active)} video đang tải/chờ sẽ bị dừng."
        if not messagebox.askyesno(APP_NAME, msg):
            return
        self.updating = True

        def prog(done, total):
            pct = f"{done * 100 // total}%" if total else f"{done // 1048576} MB"
            self.ui_q.put(("update_progress", f"Đang tải bản mới… {pct}"))

        def work():
            try:
                path = core.download_app_update(info, prog)
                self.ui_q.put(("update_progress", "Đang cài đặt…"))
                self.ui_q.put(("update_ready", path))
            except Exception as e:
                self.ui_q.put(("update_failed", str(e)))
        threading.Thread(target=work, daemon=True).start()

    # ------------------------------------------------------------- tools
    def refresh_tools(self):
        def work():
            yv = core.tool_version(self.manager.ytdlp()) or "chưa có"
            ff = "đã có" if self.manager.ffmpeg() else "chưa có"
            self.ui_q.put(("tools", f"yt-dlp: {yv}   •   ffmpeg: {ff}"))
            if self.listen_ok:
                self.ui_q.put(("status", f"Sẵn sàng  •  đang nhận lệnh từ trình duyệt (cổng {PORT})  •  "
                                         f"yt-dlp {yv}  •  v{VERSION}"))
            else:
                self.ui_q.put(("status", f"⚠ Cổng {PORT} đang bị chương trình khác dùng – tiện ích trình duyệt "
                                         f"sẽ không kết nối được."))
        if self.listen_ok:
            self.pill.config(text="●  Đã kết nối trình duyệt", fg=C["green"])
        else:
            self.pill.config(text="●  Lỗi cổng kết nối", fg=C["red"])
        threading.Thread(target=work, daemon=True).start()

    def check_tools(self):
        missing = []
        if not self.manager.ytdlp():
            missing.append("yt-dlp (bộ tải, ~18 MB)")
        if not self.manager.ffmpeg():
            missing.append("ffmpeg (ghép hình + tiếng cho video HD, ~90 MB)")
        if missing and IS_WIN:
            if messagebox.askyesno(APP_NAME, "Cần tải thêm công cụ từ GitHub:\n\n• " + "\n• ".join(missing) +
                                   "\n\nTải ngay?"):
                self.update_tools(only_missing=True)

    def update_tools(self, only_missing=False):
        def prog(name):
            def f(done, total):
                pct = f" {done * 100 // total}%" if total else f" {done // 1048576} MB"
                self.ui_q.put(("status", f"Đang tải {name}…{pct}"))
            return f

        def work():
            msgs = []
            try:
                if not (only_missing and self.manager.ytdlp()):
                    self.ui_q.put(("status", "Đang cập nhật yt-dlp…"))
                    msgs.append(core.install_ytdlp(prog("yt-dlp"), self.cfg["ytdlp_channel"]))
                    self.cfg["last_ytdlp_update"] = time.time()
                if not self.manager.ffmpeg():
                    msgs.append(core.install_ffmpeg(prog("ffmpeg")))
            except Exception as e:
                msgs.append(f"Lỗi: {e}")
            self.ui_q.put(("refresh", None))
            self.ui_q.put(("info", "\n".join(m.strip() for m in msgs if m.strip()) or "Đã xong."))
        threading.Thread(target=work, daemon=True).start()


def main():
    if core.ping_running_instance():
        try:
            import ctypes
            ctypes.windll.user32.MessageBoxW(0, "VidCatch đã đang chạy (xem ở khay hệ thống).", APP_NAME, 0x40)
        except Exception:
            print("VidCatch đã đang chạy.")
        return
    if IS_WIN:
        try:
            import ctypes
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except Exception:
            pass
    root = tk.Tk()
    app = App(root, start_minimized="--minimized" in sys.argv)
    for a in sys.argv:
        if a.startswith("--page="):
            app.show_page(a[7:])
    root.mainloop()


if __name__ == "__main__":
    main()
