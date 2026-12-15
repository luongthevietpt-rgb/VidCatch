"""VidCatch core: cấu hình, hàng đợi tải (yt-dlp), máy chủ cục bộ nhận lệnh từ tiện ích trình duyệt.

Không phụ thuộc giao diện, có thể chạy/kiểm thử độc lập.
"""
from __future__ import annotations

import json
import os
import queue
import re
import shutil
import subprocess
import sys
import threading
import time
import urllib.request
import uuid
import zipfile
import hashlib
import tempfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse

APP_NAME = "VidCatch"
VERSION = "1.2.0"
UPDATE_REPO = "luongthevietpt-rgb/VidCatch"  # nơi phát hành bản cập nhật (GitHub Releases)
PORT = 47821
IS_WIN = os.name == "nt"

YTDLP_URL = "https://github.com/yt-dlp/yt-dlp/releases/latest/download/yt-dlp.exe"
YTDLP_NIGHTLY_URL = "https://github.com/yt-dlp/yt-dlp-nightly-builds/releases/latest/download/yt-dlp.exe"

# Lỗi thường gặp của yt-dlp -> (trạng thái ngắn, giải thích tiếng Việt)
_HINT_STREAM = ("Cách xử lý:\n"
                "1) Vào Cài đặt → chọn yt-dlp bản “Nightly” → bấm Cập nhật công cụ rồi thử lại.\n"
                "2) Hoặc bấm phát video trên web vài giây, mở bảng tiện ích VidCatch (biểu tượng cam trên "
                "thanh công cụ) và bấm Tải ở luồng m3u8/mp4 bắt được.")
ERROR_RULES = [
    (("drm",), "Video có DRM",
     "Video được bảo vệ bản quyền bằng DRM nên không thể tải (Netflix, gói VIP, phim trả phí…)."),
    (("not a bot", "sign in to confirm"), "Bị chặn tạm thời",
     "YouTube đang yêu cầu xác minh “không phải bot”. Hãy cập nhật công cụ (bản Nightly), đợi vài phút rồi thử lại."),
    (("private video", "this video is private"), "Video riêng tư", "Video này để chế độ riêng tư."),
    (("login", "log in", "sign in", "cookies", "members-only", "premium", "subscriber"), "Cần đăng nhập",
     "Video cần đăng nhập / tài khoản VIP / thành viên mới xem được."),
    (("geo", "not available in your country", "not available in your region"), "Bị giới hạn vùng",
     "Video bị giới hạn theo quốc gia, không xem được từ Việt Nam."),
    (("http error 403", "forbidden"), "Máy chủ từ chối (403)",
     "Máy chủ từ chối tải (link hết hạn hoặc chặn tải). Hãy tải lại trang, phát video rồi thử lại.\n\n" + _HINT_STREAM),
    (("http error 404", "not found"), "Không tìm thấy (404)", "Không tìm thấy video – có thể đã bị xóa."),
    (("unable to extract", "unsupported url", "next.js", "nuxt", "no video formats", "unable to download webpage",
      "please report this issue"), "Trang chưa hỗ trợ",
     "Trang web này vừa đổi cấu trúc hoặc chưa được hỗ trợ, nên công cụ tải chưa đọc được video "
     "(lỗi từ phía yt-dlp, thường được sửa sau vài ngày đến vài tuần).\n\n" + _HINT_STREAM),
]


def explain_error(errors: list[str]) -> tuple[str, str]:
    """Trả về (trạng thái ngắn, giải thích) từ danh sách lỗi của các lần thử."""
    # bỏ đoạn hướng dẫn báo lỗi chung của yt-dlp ("please report this issue… confirm you are on the latest…")
    cleaned = []
    for e in errors:
        low = (e or "").lower()
        cut = low.find("please report this issue")
        cleaned.append((low[:cut] + " please report this issue") if cut >= 0 else low)
    joined = " ".join(cleaned)
    for keys, short, text in ERROR_RULES:
        if any(k in joined for k in keys):
            return short, text
    return "Lỗi", "Không tải được video này.\n\n" + _HINT_STREAM
FFMPEG_URL = "https://github.com/yt-dlp/FFmpeg-Builds/releases/download/latest/ffmpeg-master-latest-win64-gpl.zip"

QUALITIES = {
    "best": ("Tốt nhất", "bv*+ba/b"),
    "1080": ("1080p", "bv*[height<=1080]+ba/b[height<=1080]/b"),
    "720": ("720p", "bv*[height<=720]+ba/b[height<=720]/b"),
    "480": ("480p", "bv*[height<=480]+ba/b[height<=480]/b"),
    "audio": ("Chỉ âm thanh (MP3)", "ba/b"),
}

# Trang có trình trích xuất riêng trong yt-dlp -> ưu tiên gửi link trang thay vì link luồng.
KNOWN_SITES = (
    "youtube.com", "youtu.be", "tiktok.com", "douyin.com", "facebook.com", "fb.watch",
    "instagram.com", "threads.net", "twitter.com", "x.com", "vimeo.com", "dailymotion.com",
    "bilibili.com", "bilibili.tv", "twitch.tv", "kick.com", "reddit.com", "soundcloud.com",
    "pinterest.com", "streamable.com", "linkedin.com", "vk.com", "ok.ru", "nicovideo.jp",
    "9gag.com", "imgur.com", "tumblr.com", "rumble.com", "weibo.com", "xiaohongshu.com",
    "kuaishou.com", "zingmp3.vn", "nhaccuatui.com", "snapchat.com", "bandcamp.com",
)

ANSI_RE = re.compile(r"\x1b\[[0-9;]*m")


# ----------------------------------------------------------------------------- paths
def app_dir() -> str:
    if getattr(sys, "frozen", False):
        return os.path.dirname(sys.executable)
    return os.path.dirname(os.path.abspath(__file__))


def data_dir() -> str:
    base = os.environ.get("APPDATA") if IS_WIN else os.path.expanduser("~/.config")
    d = os.path.join(base or os.path.expanduser("~"), APP_NAME)
    os.makedirs(d, exist_ok=True)
    return d


def resource_path(rel: str) -> str:
    base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base, rel)


def find_tool(name: str) -> str | None:
    exe = name + (".exe" if IS_WIN else "")
    for d in (app_dir(), data_dir(), os.path.join(app_dir(), "bin"), os.path.join(data_dir(), "bin")):
        p = os.path.join(d, exe)
        if os.path.isfile(p):
            return p
    return shutil.which(name)


def default_download_dir() -> str:
    home = os.path.expanduser("~")
    d = os.path.join(home, "Downloads")
    if not os.path.isdir(d):
        d = home
    return os.path.join(d, APP_NAME)


def host_matches(url: str, domains) -> bool:
    try:
        host = (urlparse(url).hostname or "").lower()
    except ValueError:
        return False
    return any(host == d or host.endswith("." + d) for d in domains)


def is_http(url) -> bool:
    return isinstance(url, str) and url.lower().startswith(("http://", "https://")) and len(url) < 8000


# ----------------------------------------------------------------------------- config
class Config:
    DEFAULTS = {
        "download_dir": default_download_dir(),
        "quality": "best",
        "max_concurrent": 3,
        "autostart": False,
        "show_on_new": True,
        "minimize_to_tray": True,
        "ytdlp_channel": "stable",
        "auto_check_update": True,     # tự kiểm tra bản VidCatch mới
        "auto_update_ytdlp": True,     # tự cập nhật yt-dlp mỗi ngày
        "last_ytdlp_update": 0,
        "skip_version": "",
    }

    def __init__(self, path: str | None = None):
        self.path = path or os.path.join(data_dir(), "config.json")
        self.data = dict(self.DEFAULTS)
        try:
            with open(self.path, encoding="utf-8") as f:
                self.data.update(json.load(f))
        except (OSError, ValueError):
            pass

    def __getitem__(self, k):
        return self.data.get(k, self.DEFAULTS.get(k))

    def __setitem__(self, k, v):
        self.data[k] = v
        self.save()

    def save(self):
        try:
            with open(self.path, "w", encoding="utf-8") as f:
                json.dump(self.data, f, ensure_ascii=False, indent=2)
        except OSError:
            pass


# ----------------------------------------------------------------------------- jobs
class Job:
    def __init__(self, candidates, quality, title="", referer="", user_agent="", source="", subdir="", group=""):
        self.id = uuid.uuid4().hex[:10]
        self.candidates = candidates  # danh sách URL thử lần lượt
        self.quality = quality if quality in QUALITIES else "best"
        self.title = title or candidates[0]
        self.referer = referer
        self.user_agent = user_agent
        self.source = source or candidates[0]
        self.subdir = subdir      # thư mục con (tên kênh) khi tải cả kênh
        self.group = group        # tên kênh/playlist để hiển thị
        self.skipped = False
        self.status = "Đang chờ"
        self.state = "queued"  # queued|running|done|error|cancelled
        self.percent = 0.0
        self.speed = ""
        self.eta = ""
        self.size = ""
        self.filepath = ""
        self.error = ""
        self.proc: subprocess.Popen | None = None
        self.cancelled = False

    def to_dict(self):
        return {k: getattr(self, k) for k in (
            "id", "title", "status", "state", "percent", "speed", "eta", "size", "filepath", "error", "source", "group")}


class DownloadManager:
    def __init__(self, config: Config, on_update=None):
        self.config = config
        self.jobs: dict[str, Job] = {}
        self.order: list[str] = []
        self.lock = threading.Lock()
        self.on_update = on_update or (lambda job: None)
        self._q: queue.Queue = queue.Queue()
        self._workers = 0
        self._running = 0
        self._cv = threading.Condition()
        self.set_concurrency(int(config["max_concurrent"] or 3))

    # ---- tools
    @staticmethod
    def ytdlp():
        return find_tool("yt-dlp")

    @staticmethod
    def ffmpeg():
        return find_tool("ffmpeg")

    # ---- public API
    def set_concurrency(self, n: int):
        """Số video tải cùng lúc (1-8). Thay đổi có hiệu lực ngay."""
        n = max(1, min(8, int(n)))
        with self._cv:
            self._limit = n
            self._cv.notify_all()
        while self._workers < 8:  # tạo sẵn đủ luồng, giới hạn thật nằm ở _limit
            self._workers += 1
            threading.Thread(target=self._worker, daemon=True).start()

    def _worker(self):
        while True:
            job = self._q.get()
            with self._cv:
                while self._running >= self._limit:
                    self._cv.wait()
                self._running += 1
            try:
                if not job.cancelled and job.id in self.jobs:
                    self._run(job)
            except Exception as e:  # không để luồng chết
                self._set(job, state="error", status="Lỗi", error=str(e))
            finally:
                with self._cv:
                    self._running -= 1
                    self._cv.notify_all()

    def add(self, candidates, quality=None, title="", referer="", user_agent="", source="",
            subdir="", group="") -> Job:
        job = Job(candidates, quality or self.config["quality"], title, referer, user_agent, source, subdir, group)
        with self.lock:
            self.jobs[job.id] = job
            self.order.append(job.id)
        self.on_update(job)
        self._q.put(job)
        return job

    def add_many(self, items, quality=None, subdir="", group=""):
        """items: list of (url, title). Dùng cho tải cả kênh."""
        return [self.add([u], quality, title=t or u, source=u, subdir=subdir, group=group) for u, t in items]

    def cancel(self, job_id):
        job = self.jobs.get(job_id)
        if not job or job.state not in ("queued", "running"):
            return
        job.cancelled = True
        if job.proc and job.proc.poll() is None:
            try:
                if IS_WIN:
                    subprocess.run(["taskkill", "/F", "/T", "/PID", str(job.proc.pid)],
                                   capture_output=True, creationflags=0x08000000)
                else:
                    job.proc.kill()
            except OSError:
                pass
        self._set(job, state="cancelled", status="Đã hủy")

    def retry(self, job_id):
        job = self.jobs.get(job_id)
        if job and job.state in ("error", "cancelled"):
            return self.add(job.candidates, job.quality, job.title, job.referer, job.user_agent, job.source,
                            job.subdir, job.group)

    def remove(self, job_id):
        self.cancel(job_id)
        with self.lock:
            self.jobs.pop(job_id, None)
            if job_id in self.order:
                self.order.remove(job_id)

    # ---- internals
    def _set(self, job, **kw):
        for k, v in kw.items():
            setattr(job, k, v)
        self.on_update(job)

    def _build_cmd(self, job: Job, url: str) -> list[str]:
        out_dir = self.config["download_dir"]
        if job.subdir:
            out_dir = os.path.join(out_dir, job.subdir)
        os.makedirs(out_dir, exist_ok=True)
        fmt = QUALITIES[job.quality][1]
        cmd = [
            self.ytdlp(), url,
            "-f", fmt,
            "-o", os.path.join(out_dir, "%(title).150B [%(id)s].%(ext)s"),
            "--no-playlist", "--newline", "--progress", "--no-simulate",
            "--color", "no_color", "--encoding", "utf-8",
            "--windows-filenames", "--trim-filenames", "200", "--no-mtime",
            "--concurrent-fragments", "4",
            "--progress-template",
            "download:__PROG__%(progress._percent_str)s|%(progress._speed_str)s|%(progress._eta_str)s"
            "|%(progress._total_bytes_str)s|%(progress._total_bytes_estimate_str)s",
            "-O", "before_dl:__TITLE__%(title)s",
            "-O", "after_move:__FILE__%(filepath)s",
        ]
        if job.subdir:  # tải cả kênh: ghi nhớ video đã tải để lần sau bỏ qua
            cmd += ["--download-archive", os.path.join(out_dir, ".vidcatch-da-tai.txt")]
        ff = self.ffmpeg()
        if ff:
            cmd += ["--ffmpeg-location", ff]
        if job.quality == "audio":
            if ff:
                cmd += ["-x", "--audio-format", "mp3", "--audio-quality", "0"]
        elif ff:
            cmd += ["--merge-output-format", "mp4"]
        if job.referer and is_http(job.referer):
            cmd += ["--add-headers", f"Referer:{job.referer}"]
        if job.user_agent and len(job.user_agent) < 500:
            cmd += ["--add-headers", f"User-Agent:{job.user_agent}"]
        return cmd

    def _run(self, job: Job):
        if job.cancelled:
            return
        if not self.ytdlp():
            self._set(job, state="error", status="Thiếu yt-dlp", error="Chưa có yt-dlp. Bấm 'Cập nhật công cụ'.")
            return
        errors, raw = [], []
        for i, url in enumerate(job.candidates):
            if job.cancelled:
                return
            note = f" (cách {i + 1}/{len(job.candidates)})" if len(job.candidates) > 1 else ""
            self._set(job, state="running", status="Đang phân tích" + note, percent=0.0)
            ok, err = self._run_one(job, url)
            if ok or job.cancelled:
                return
            short_url = url if len(url) < 90 else url[:87] + "…"
            raw.append(err or "")
            errors.append(f"Cách {i + 1}: {short_url}\n   → {err or 'không rõ lỗi'}")
        short, text = explain_error(raw)
        self._set(job, state="error", status=short, error=text + "\n\nChi tiết kỹ thuật:\n" + "\n".join(errors))

    def _run_one(self, job: Job, url: str):
        env = dict(os.environ, PYTHONIOENCODING="utf-8", PYTHONUTF8="1")
        flags = 0x08000000 if IS_WIN else 0  # CREATE_NO_WINDOW
        try:
            job.proc = subprocess.Popen(
                self._build_cmd(job, url), stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                stdin=subprocess.DEVNULL, env=env, creationflags=flags)
        except OSError as e:
            return False, str(e)
        last_err = ""
        merging = False
        got_file = False
        for raw in job.proc.stdout:
            line = ANSI_RE.sub("", raw.decode("utf-8", "replace")).strip()
            if not line or job.cancelled:
                continue
            if line.startswith("__PROG__"):
                parts = (line[8:].split("|") + [""] * 5)[:5]
                pct = parts[0].replace("%", "").strip()
                try:
                    p = float(pct)
                except ValueError:
                    p = job.percent
                size = parts[3].strip() if "N/A" not in parts[3] else parts[4].strip()
                self._set(job, percent=p, speed=parts[1].strip().replace("N/A", ""),
                          eta=parts[2].strip().replace("N/A", ""), size=size.replace("N/A", "").lstrip("~ "),
                          status="Đang tải" if not merging else job.status)
            elif line.startswith("__TITLE__"):
                t = line[9:].strip()
                if t and t != "NA":
                    self._set(job, title=t)
            elif line.startswith("__FILE__"):
                got_file = True
                self._set(job, filepath=line[8:].strip())
            elif line.startswith("[Merger]") or line.startswith("[ExtractAudio]") or line.startswith("[VideoRemuxer]"):
                merging = True
                self._set(job, status="Đang ghép/chuyển đổi", percent=100.0)
            elif "has already been recorded in the archive" in line:
                job.skipped = True
            elif line.startswith("ERROR:"):
                last_err = line[6:].strip()
        code = job.proc.wait()
        if job.cancelled:
            return False, ""
        if code == 0:
            if not got_file and job.subdir:
                job.skipped = True
            self._set(job, state="done", status="Đã có – bỏ qua" if job.skipped else "Hoàn tất",
                      percent=100.0, speed="", eta="")
            return True, ""
        return False, last_err


def build_candidates(page_url="", src="", link_url="", sniffed=None) -> list[str]:
    """Sắp xếp các nguồn có thể tải, nguồn đáng tin nhất trước."""
    out: list[str] = []

    def add(u):
        if is_http(u) and u not in out:
            out.append(u)

    for u in (link_url, page_url):
        if host_matches(u, KNOWN_SITES):
            add(u)
    add(src)
    media = [m for m in (sniffed or []) if isinstance(m, dict) and is_http(m.get("url"))]
    rank = {"hls": 0, "dash": 1, "video": 2, "audio": 3}
    media.sort(key=lambda m: (rank.get(m.get("kind"), 9), -int(m.get("size") or 0)))
    for m in media[:4]:
        add(m["url"])
    add(link_url)
    add(page_url)
    return out


# ----------------------------------------------------------------------------- channel / playlist
CHANNEL_KINDS = {
    "videos": "Video thường",
    "shorts": "Shorts",
    "streams": "Livestream",
    "all": "Tất cả (Video + Shorts + Live)",
}
_YT_TAB_RE = re.compile(r"/(videos|shorts|streams|live|featured|playlists|community|podcasts)/?$", re.I)


def is_youtube(url: str) -> bool:
    return host_matches(url, ("youtube.com", "youtu.be"))


def is_youtube_channel(url: str) -> bool:
    if not is_youtube(url):
        return False
    path = urlparse(url).path
    return bool(re.match(r"^/(@[^/]+|channel/[^/]+|c/[^/]+|user/[^/]+)", path))


def channel_urls(url: str, kind: str = "videos") -> list[str]:
    """Kênh YouTube có nhiều tab; trả về link tab tương ứng. Trang khác giữ nguyên."""
    url = url.strip()
    if not is_youtube_channel(url):
        return [url]
    u = urlparse(url)
    m = re.match(r"^/(@[^/]+|channel/[^/]+|c/[^/]+|user/[^/]+)", u.path)
    base = f"https://www.youtube.com/{m.group(1)}"
    tabs = ["videos", "shorts", "streams"] if kind == "all" else [kind if kind in CHANNEL_KINDS else "videos"]
    return [f"{base}/{t}" for t in tabs]


def safe_folder(name: str) -> str:
    name = re.sub(r'[<>:"/\\|?*\x00-\x1f]', " ", name or "").strip(" .")
    name = re.sub(r"\s+", " ", name)
    return name[:80] or "Kenh"


def _fmt_duration(sec) -> str:
    try:
        sec = int(float(sec))
    except (TypeError, ValueError):
        return ""
    h, r = divmod(sec, 3600)
    m, s_ = divmod(r, 60)
    return f"{h}:{m:02d}:{s_:02d}" if h else f"{m}:{s_:02d}"


def _fmt_views(v) -> str:
    try:
        v = int(v)
    except (TypeError, ValueError):
        return ""
    for div, suf in ((1_000_000_000, "B"), (1_000_000, "M"), (1_000, "K")):
        if v >= div:
            return f"{v / div:.1f}".rstrip("0").rstrip(".") + suf
    return str(v)


def _fmt_date(d) -> str:
    d = str(d or "")
    return f"{d[6:8]}/{d[4:6]}/{d[:4]}" if len(d) == 8 and d.isdigit() else ""


class ChannelLister:
    """Lấy danh sách video của kênh/playlist bằng yt-dlp --flat-playlist (không tải video)."""

    def __init__(self, url, kind="videos", limit=0, on_entry=None, on_done=None):
        self.urls = channel_urls(url, kind)
        self.limit = max(0, int(limit or 0))
        self.on_entry = on_entry or (lambda e: None)
        self.on_done = on_done or (lambda ok, msg, name: None)
        self.proc = None
        self.stopped = False
        self.count = 0
        self.name = ""

    def start(self):
        threading.Thread(target=self._run, daemon=True).start()
        return self

    def stop(self):
        self.stopped = True
        if self.proc and self.proc.poll() is None:
            try:
                self.proc.kill()
            except OSError:
                pass

    def _run(self):
        ytdlp = find_tool("yt-dlp")
        if not ytdlp:
            return self.on_done(False, "Chưa có yt-dlp. Vào Cài đặt → Cập nhật công cụ.", "")
        last_err = ""
        seen = set()
        for url in self.urls:
            if self.stopped:
                break
            cmd = [ytdlp, url, "--flat-playlist", "--ignore-errors", "--no-warnings", "--encoding", "utf-8",
                   "--color", "no_color",
                   "--print", "__E__%(.{id,title,url,webpage_url,duration,view_count,upload_date,timestamp,"
                              "playlist_title,playlist_uploader,channel,uploader})j"]
            if self.limit:
                remaining = self.limit - self.count
                if remaining <= 0:
                    break
                cmd += ["--playlist-items", f"1:{remaining}"]
            try:
                self.proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                             stdin=subprocess.DEVNULL,
                                             env=dict(os.environ, PYTHONIOENCODING="utf-8", PYTHONUTF8="1"),
                                             creationflags=0x08000000 if IS_WIN else 0)
            except OSError as e:
                return self.on_done(False, str(e), "")
            for raw in self.proc.stdout:
                line = ANSI_RE.sub("", raw.decode("utf-8", "replace")).strip()
                if line.startswith("__E__"):
                    try:
                        d = json.loads(line[5:])
                    except ValueError:
                        continue
                    vurl = d.get("url") if is_http(d.get("url")) else (d.get("webpage_url") or "")
                    if not is_http(vurl) and d.get("id") and is_youtube(url):
                        vurl = f"https://www.youtube.com/watch?v={d['id']}"
                    if not is_http(vurl) or vurl in seen:
                        continue
                    seen.add(vurl)
                    if not self.name:
                        self.name = (d.get("playlist_uploader") or d.get("channel") or d.get("uploader")
                                     or d.get("playlist_title") or "")
                        self.name = re.sub(r"\s*-\s*(Videos|Shorts|Live)$", "", self.name)
                    self.count += 1
                    date = d.get("upload_date") or ""
                    if not date and d.get("timestamp"):
                        date = time.strftime("%Y%m%d", time.localtime(int(d["timestamp"])))
                    self.on_entry({
                        "url": vurl,
                        "title": d.get("title") or vurl,
                        "duration": _fmt_duration(d.get("duration")),
                        "views": _fmt_views(d.get("view_count")),
                        "date": _fmt_date(date),
                        "kind": "Shorts" if "/shorts" in url or "/shorts/" in vurl else
                                ("Live" if url.endswith("/streams") else "Video"),
                    })
                    if self.limit and self.count >= self.limit:
                        self.stop()
                        break
                elif line.startswith("ERROR:"):
                    last_err = line[6:].strip()
            self.proc.wait()
        if self.count:
            self.on_done(True, f"Tìm thấy {self.count} video.", self.name)
        elif self.stopped:
            self.on_done(False, "Đã dừng.", self.name)
        else:
            self.on_done(False, last_err or "Không tìm thấy video nào. Kiểm tra lại link kênh/playlist.", self.name)


# ----------------------------------------------------------------------------- tool installer
def download_file(url, dest, progress=None):
    tmp = dest + ".part"
    req = urllib.request.Request(url, headers={"User-Agent": f"{APP_NAME}/{VERSION}"})
    with urllib.request.urlopen(req, timeout=60) as r, open(tmp, "wb") as f:
        total = int(r.headers.get("Content-Length") or 0)
        done = 0
        while True:
            chunk = r.read(1 << 16)
            if not chunk:
                break
            f.write(chunk)
            done += len(chunk)
            if progress:
                progress(done, total)
    os.replace(tmp, dest)


def install_ytdlp(progress=None, channel="stable") -> str:
    """channel: 'stable' (ổn định) hoặc 'nightly' (sửa lỗi trang web nhanh hơn, cập nhật hằng ngày)."""
    channel = "nightly" if channel == "nightly" else "stable"
    existing = find_tool("yt-dlp")
    if existing and os.access(existing, os.W_OK) and IS_WIN:
        r = subprocess.run([existing, "--update-to", channel], capture_output=True, creationflags=0x08000000)
        out = (r.stdout.decode("utf-8", "replace") + r.stderr.decode("utf-8", "replace")).strip()
        if r.returncode == 0:
            return f"yt-dlp ({'Nightly' if channel == 'nightly' else 'Ổn định'}): {out.splitlines()[-1] if out else 'OK'}"
        # tự cập nhật lỗi -> tải bản mới đè lên
        dest = existing
    else:
        dest = os.path.join(data_dir(), "yt-dlp.exe")
    download_file(YTDLP_NIGHTLY_URL if channel == "nightly" else YTDLP_URL, dest, progress)
    return f"Đã tải yt-dlp bản {'Nightly' if channel == 'nightly' else 'Ổn định'} mới nhất."


def install_ffmpeg(progress=None) -> str:
    bindir = os.path.join(data_dir(), "bin")
    os.makedirs(bindir, exist_ok=True)
    zpath = os.path.join(data_dir(), "ffmpeg.zip")
    download_file(FFMPEG_URL, zpath, progress)
    with zipfile.ZipFile(zpath) as z:
        for name in z.namelist():
            base = os.path.basename(name)
            if base in ("ffmpeg.exe", "ffprobe.exe"):
                with z.open(name) as src, open(os.path.join(bindir, base), "wb") as dst:
                    shutil.copyfileobj(src, dst)
    os.remove(zpath)
    return "Đã cài ffmpeg."


def tool_version(path) -> str:
    if not path:
        return ""
    try:
        r = subprocess.run([path, "--version"], capture_output=True, timeout=15,
                           creationflags=0x08000000 if IS_WIN else 0)
        return r.stdout.decode("utf-8", "replace").splitlines()[0].strip()
    except (OSError, subprocess.SubprocessError, IndexError):
        return ""


# ----------------------------------------------------------------------------- app self-update
def _ver_tuple(v: str):
    nums = re.findall(r"\d+", v or "")
    return tuple(int(x) for x in nums[:4]) + (0,) * (4 - min(4, len(nums)))


def is_newer(remote: str, local: str = VERSION) -> bool:
    return _ver_tuple(remote) > _ver_tuple(local)


def check_app_update(timeout=10):
    """Hỏi GitHub Releases. Trả về dict thông tin bản mới, hoặc None nếu đang dùng bản mới nhất.
    Ném lỗi nếu không kết nối được."""
    req = urllib.request.Request(
        f"https://api.github.com/repos/{UPDATE_REPO}/releases/latest",
        headers={"User-Agent": f"{APP_NAME}/{VERSION}", "Accept": "application/vnd.github+json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        rel = json.loads(r.read())
    tag = str(rel.get("tag_name") or "")
    if not tag or not is_newer(tag):
        return None
    asset = next((a for a in rel.get("assets", [])
                  if re.match(r"(?i)^VidCatch-Setup-.*\.exe$", a.get("name", ""))), None)
    if not asset:
        return None
    digest = str(asset.get("digest") or "")
    return {
        "version": tag.lstrip("vV"),
        "notes": (rel.get("body") or "").strip(),
        "url": asset["browser_download_url"],
        "name": asset["name"],
        "size": int(asset.get("size") or 0),
        "sha256": digest.split(":", 1)[1].lower() if digest.startswith("sha256:") else "",
        "page": rel.get("html_url") or f"https://github.com/{UPDATE_REPO}/releases",
    }


def download_app_update(info, progress=None) -> str:
    """Tải bộ cài về thư mục tạm và kiểm tra dung lượng + SHA-256. Trả về đường dẫn file."""
    url = info["url"]
    if not url.startswith(f"https://github.com/{UPDATE_REPO}/releases/download/"):
        raise ValueError("Link cập nhật không đúng nguồn GitHub của VidCatch.")
    dest = os.path.join(tempfile.gettempdir(), info["name"])
    download_file(url, dest, progress)
    size = os.path.getsize(dest)
    if info.get("size") and size != info["size"]:
        os.remove(dest)
        raise ValueError("File cập nhật tải về bị thiếu, hãy thử lại.")
    if info.get("sha256"):
        h = hashlib.sha256()
        with open(dest, "rb") as f:
            for chunk in iter(lambda: f.read(1 << 20), b""):
                h.update(chunk)
        if h.hexdigest() != info["sha256"]:
            os.remove(dest)
            raise ValueError("File cập nhật không khớp mã kiểm tra (SHA-256) – đã hủy để an toàn.")
    return dest


def run_installer(path):
    """Chạy bộ cài ở chế độ im lặng; bộ cài tự đóng VidCatch cũ và mở lại bản mới."""
    args = [path, "/SILENT", "/SUPPRESSMSGBOXES", "/NORESTART", "/CLOSEAPPLICATIONS"]
    if IS_WIN:
        subprocess.Popen(args, creationflags=0x00000008 | 0x00000200)  # DETACHED_PROCESS | NEW_PROCESS_GROUP
    else:
        subprocess.Popen(args)


def ytdlp_update_due(config) -> bool:
    return bool(config["auto_update_ytdlp"]) and time.time() - float(config["last_ytdlp_update"] or 0) > 20 * 3600


# ----------------------------------------------------------------------------- local server
ALLOWED_ORIGIN_PREFIXES = ("chrome-extension://", "moz-extension://", "extension://", "safari-web-extension://")


def make_handler(manager: DownloadManager, on_new_job=None, on_channel=None):
    class Handler(BaseHTTPRequestHandler):
        server_version = f"{APP_NAME}/{VERSION}"

        def log_message(self, *a):  # im lặng
            pass

        def _host_ok(self):
            # Chặn tấn công DNS rebinding: chỉ nhận Host là địa chỉ máy cục bộ.
            host = self.headers.get("Host", "").rsplit(":", 1)[0].strip("[]").lower()
            return host in ("127.0.0.1", "localhost", "::1")

        def _origin_ok(self, allow_missing=False):
            # Chỉ chấp nhận yêu cầu từ tiện ích trình duyệt. Trang web không thể giả mạo Origin,
            # nên website lạ không thể ra lệnh cho app tải gì đó.
            if not self._host_ok():
                return False
            origin = self.headers.get("Origin", "")
            if not origin:
                return allow_missing  # Chrome không gửi Origin cho GET từ tiện ích
            return origin.startswith(ALLOWED_ORIGIN_PREFIXES)

        def _send(self, code, obj):
            body = json.dumps(obj, ensure_ascii=False).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            origin = self.headers.get("Origin", "")
            if origin.startswith(ALLOWED_ORIGIN_PREFIXES):
                self.send_header("Access-Control-Allow-Origin", origin)
            self.end_headers()
            self.wfile.write(body)

        def do_OPTIONS(self):
            if not self._origin_ok():
                self.send_response(403)
                self.end_headers()
                return
            self.send_response(204)
            self.send_header("Access-Control-Allow-Origin", self.headers.get("Origin"))
            self.send_header("Access-Control-Allow-Methods", "GET, POST")
            self.send_header("Access-Control-Allow-Headers", "Content-Type")
            self.end_headers()

        def do_GET(self):
            # GET chỉ đọc; trang web lạ không đọc được kết quả vì không có header CORS.
            if not self._origin_ok(allow_missing=True):
                return self._send(403, {"ok": False, "error": "forbidden"})
            if self.path == "/ping":
                return self._send(200, {"ok": True, "app": APP_NAME, "version": VERSION,
                                        "ytdlp": bool(manager.ytdlp()), "ffmpeg": bool(manager.ffmpeg())})
            if self.path == "/jobs":
                return self._send(200, {"ok": True, "jobs": [manager.jobs[i].to_dict()
                                                            for i in manager.order[-30:] if i in manager.jobs]})
            self._send(404, {"ok": False})

        def do_POST(self):
            if not self._origin_ok():
                return self._send(403, {"ok": False, "error": "forbidden"})
            if self.path not in ("/download", "/channel"):
                return self._send(404, {"ok": False})
            if "application/json" not in self.headers.get("Content-Type", ""):
                return self._send(415, {"ok": False, "error": "json required"})
            try:
                n = min(int(self.headers.get("Content-Length") or 0), 1 << 20)
                data = json.loads(self.rfile.read(n) or b"{}")
            except (ValueError, OSError):
                return self._send(400, {"ok": False, "error": "bad json"})
            if self.path == "/channel":
                url = str(data.get("url") or "")
                if not is_http(url):
                    return self._send(400, {"ok": False, "error": "Link kênh không hợp lệ."})
                if on_channel:
                    on_channel(url)
                return self._send(200, {"ok": True})
            cands = build_candidates(data.get("pageUrl", ""), data.get("src", ""),
                                     data.get("linkUrl", ""), data.get("sniffed"))
            if not cands:
                return self._send(400, {"ok": False, "error": "Không tìm thấy link video hợp lệ."})
            title = str(data.get("title") or "")[:300]
            job = manager.add(cands, data.get("quality"), title=title,
                              referer=str(data.get("referer") or ""),
                              user_agent=str(data.get("userAgent") or ""),
                              source=str(data.get("pageUrl") or cands[0]))
            if on_new_job:
                on_new_job(job)
            self._send(200, {"ok": True, "id": job.id})

    return Handler


def start_server(manager: DownloadManager, on_new_job=None, port=PORT, on_channel=None) -> ThreadingHTTPServer:
    """Khởi động server; ném OSError nếu cổng đã bị chiếm (app đang chạy)."""
    srv = ThreadingHTTPServer(("127.0.0.1", port), make_handler(manager, on_new_job, on_channel))
    srv.daemon_threads = True
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv


def ping_running_instance(port=PORT) -> bool:
    try:
        req = urllib.request.Request(f"http://127.0.0.1:{port}/ping",
                                     headers={"Origin": "extension://vidcatch-self"})
        with urllib.request.urlopen(req, timeout=1.5) as r:
            return json.loads(r.read()).get("app") == APP_NAME
    except Exception:
        return False


if __name__ == "__main__":  # chạy không giao diện để thử
    cfg = Config()
    mgr = DownloadManager(cfg, on_update=lambda j: print(f"[{j.state}] {j.percent:5.1f}% {j.status} {j.title}"))
    start_server(mgr)
    print(f"{APP_NAME} đang nghe tại 127.0.0.1:{PORT} (Ctrl+C để thoát)")
    while True:
        time.sleep(1)
