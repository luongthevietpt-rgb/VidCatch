// VidCatch – hiện nút "Tải video" trên video (kiểu IDM).
(() => {
  if (window.__vidcatchLoaded) return;
  window.__vidcatchLoaded = true;

  const MIN_W = 200, MIN_H = 110;
  const QUALITIES = [
    ["best", "Chất lượng tốt nhất"],
    ["1080", "1080p"],
    ["720", "720p"],
    ["480", "480p"],
    ["audio", "Chỉ âm thanh (MP3)"],
  ];
  // Link trỏ tới 1 video cụ thể (TikTok, Facebook reel, YouTube shorts…)
  const VIDEO_PATH = /\/(video|videos|reel|reels|shorts|v|p|status)\/[\w-]+|\/watch\b|[?&]v=[\w-]/i;

  let host, root, bar, mainBtn, menuEl, toastEl;
  let current = null;       // video đang gắn nút
  let hideTimer = 0, raf = 0, pinnedUntil = 0, overBar = false, menuOpen = false;

  const CSS = `
    :host{all:initial}
    .bar{position:fixed;display:none;align-items:stretch;z-index:2147483647;pointer-events:auto;
      font:700 13px/1 "Segoe UI",system-ui,-apple-system,Roboto,Arial,sans-serif;
      border-radius:9px;overflow:visible;box-shadow:0 6px 18px rgba(0,0,0,.45),0 0 0 1px rgba(255,122,0,.35);
      opacity:0;transform:translateY(-4px);transition:opacity .15s,transform .15s}
    .bar.show{display:flex}
    .bar.vis{opacity:1;transform:none}
    button{all:unset;cursor:pointer;color:#111;background:#ff7a00;display:flex;align-items:center;gap:7px;
      padding:8px 13px;white-space:nowrap;user-select:none;transition:background .12s}
    button:hover{background:#ff9533}
    .main{border-radius:9px 0 0 9px}
    .more{border-radius:0 9px 9px 0;padding:8px 10px;border-left:1px solid rgba(0,0,0,.25)}
    .logo{width:18px;height:18px;border-radius:5px;background:#111;display:flex;align-items:center;justify-content:center;flex:none}
    .ico{width:12px;height:12px;flex:none;color:#ff7a00}
    .bar.busy .main{background:#5f6368;color:#fff;cursor:progress}
    .bar.ok .main{background:#38d27a}
    .bar.err .main{background:#ff5a5a}
    .menu{position:absolute;top:calc(100% + 6px);right:0;min-width:240px;background:#1c1c20;color:#f3f3f5;border-radius:9px;
      box-shadow:0 10px 28px rgba(0,0,0,.5);border:1px solid #2c2c33;padding:6px 0;display:none}
    .menu.open{display:block}
    .menu .hd{padding:6px 14px 8px;font-size:11px;color:#9b9ba5;font-weight:700;text-transform:uppercase;letter-spacing:.05em}
    .menu .it{white-space:nowrap;padding:9px 14px;cursor:pointer;font-weight:500;display:flex;justify-content:space-between;gap:16px}
    .menu .it:hover{background:#3a2208;color:#ff9533}
    .menu .it.def::after{content:"mặc định";color:#ff7a00;font-size:11px}
    .toast{position:fixed;left:50%;bottom:28px;transform:translateX(-50%);background:#151518;color:#f3f3f5;padding:12px 16px;
      border-left:4px solid #ff7a00;border-radius:8px;font:500 13px/1.35 "Segoe UI",system-ui,sans-serif;z-index:2147483647;
      max-width:420px;box-shadow:0 8px 24px rgba(0,0,0,.45);opacity:0;transition:opacity .2s;pointer-events:none}
    .toast.vis{opacity:1}
    .toast.err{border-left-color:#ff5a5a}`;

  const ICON = `<svg class="ico" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="3"
    stroke-linecap="round" stroke-linejoin="round"><path d="M12 3v12m0 0l-5-5m5 5l5-5M4 20h16"/></svg>`;

  function ensureUI() {
    if (host && host.isConnected) return;
    host = document.createElement("vidcatch-ui");
    root = host.attachShadow({ mode: "closed" });
    root.innerHTML = `<style>${CSS}</style>
      <div class="bar" part="bar">
        <button class="main" title="Tải video này bằng VidCatch"><span class="logo">${ICON}</span><span class="lbl">Tải video</span></button>
        <button class="more" title="Chọn chất lượng">▾</button>
        <div class="menu"><div class="hd">Tải với chất lượng</div></div>
      </div>
      <div class="toast"></div>`;
    bar = root.querySelector(".bar");
    mainBtn = root.querySelector(".main");
    menuEl = root.querySelector(".menu");
    toastEl = root.querySelector(".toast");
    for (const [q, label] of QUALITIES) {
      const it = document.createElement("div");
      it.className = "it";
      it.dataset.q = q;
      it.textContent = label;
      it.addEventListener("click", (e) => { e.stopPropagation(); closeMenu(); download(q); });
      menuEl.appendChild(it);
    }
    for (const el of [mainBtn, root.querySelector(".more"), menuEl]) {
      el.addEventListener("mousedown", (e) => e.stopPropagation(), true);
      el.addEventListener("pointerdown", (e) => e.stopPropagation(), true);
    }
    mainBtn.addEventListener("click", (e) => { e.preventDefault(); e.stopPropagation(); download(); });
    root.querySelector(".more").addEventListener("click", async (e) => {
      e.preventDefault(); e.stopPropagation();
      if (menuOpen) return closeMenu();
      const def = await defaultQuality();
      menuEl.querySelectorAll(".it").forEach((it) => it.classList.toggle("def", it.dataset.q === def));
      menuEl.classList.add("open"); menuOpen = true;
    });
    bar.addEventListener("mouseenter", () => { overBar = true; clearTimeout(hideTimer); });
    bar.addEventListener("mouseleave", () => { overBar = false; scheduleHide(1200); });
    mount();
  }

  function mount() {
    const parent = document.fullscreenElement && document.fullscreenElement.tagName !== "VIDEO"
      ? document.fullscreenElement : document.documentElement;
    if (host.parentNode !== parent) parent.appendChild(host);
  }

  function closeMenu() { if (menuEl) menuEl.classList.remove("open"); menuOpen = false; }

  async function defaultQuality() {
    try { return (await chrome.storage.local.get("quality")).quality || "best"; } catch (_) { return "best"; }
  }

  // ---------------------------------------------------------------- tìm video
  function rectOf(v) {
    if (!v || !v.isConnected) return null;
    const r = v.getBoundingClientRect();
    if (r.width < MIN_W || r.height < MIN_H) return null;
    if (r.bottom < 0 || r.right < 0 || r.top > innerHeight || r.left > innerWidth) return null;
    const cs = getComputedStyle(v);
    if (cs.visibility === "hidden" || cs.display === "none" || parseFloat(cs.opacity) === 0) return null;
    return r;
  }

  function videoAt(x, y) {
    let best = null, area = Infinity;
    for (const v of document.getElementsByTagName("video")) {
      const r = rectOf(v);
      if (r && x >= r.left && x <= r.right && y >= r.top && y <= r.bottom && r.width * r.height < area) {
        best = v; area = r.width * r.height;
      }
    }
    return best;
  }

  // ---------------------------------------------------------------- hiển thị
  function place() {
    raf = 0;
    if (!current) return;
    const r = rectOf(current);
    if (!r) return hide();
    mount();
    const bw = bar.offsetWidth || 150, bh = bar.offsetHeight || 32;
    let top = Math.max(r.top + 10, 8);
    if (top + bh > r.bottom - 8) top = r.top + 4;
    const left = Math.min(Math.max(r.right - bw - 10, r.left + 4, 4), innerWidth - bw - 4);
    bar.style.top = `${Math.round(top)}px`;
    bar.style.left = `${Math.round(left)}px`;
    raf = requestAnimationFrame(place);
  }

  function show(v, pinMs = 0) {
    ensureUI();
    if (pinMs) pinnedUntil = Date.now() + pinMs;
    clearTimeout(hideTimer);
    if (current !== v) { current = v; resetState(); closeMenu(); }
    bar.classList.add("show");
    requestAnimationFrame(() => bar.classList.add("vis"));
    if (!raf) raf = requestAnimationFrame(place);
    if (pinMs) scheduleHide(pinMs);
  }

  function hide() {
    if (!bar) return;
    if (overBar || menuOpen || bar.classList.contains("busy")) return;
    bar.classList.remove("vis", "show");
    current = null;
    if (raf) cancelAnimationFrame(raf), (raf = 0);
  }

  function scheduleHide(ms) {
    clearTimeout(hideTimer);
    hideTimer = setTimeout(() => { if (Date.now() >= pinnedUntil) hide(); else scheduleHide(pinnedUntil - Date.now()); }, ms);
  }

  function resetState() {
    if (!bar) return;
    bar.classList.remove("busy", "ok", "err");
    root.querySelector(".lbl").textContent = "Tải video";
  }

  let mmPending = false;
  document.addEventListener("mousemove", (e) => {
    if (mmPending) return;
    mmPending = true;
    requestAnimationFrame(() => {
      mmPending = false;
      const v = videoAt(e.clientX, e.clientY);
      if (v) { show(v); scheduleHide(2500); }
      else if (current && !overBar) scheduleHide(900);
    });
  }, { passive: true, capture: true });

  // Video bắt đầu phát -> hiện nút vài giây (giống IDM)
  document.addEventListener("play", (e) => {
    const v = e.target;
    if (v && v.tagName === "VIDEO" && rectOf(v)) show(v, 4000);
  }, true);

  document.addEventListener("fullscreenchange", () => { if (host) mount(); });
  document.addEventListener("click", () => closeMenu(), true);

  // ---------------------------------------------------------------- tải
  function hintLink(v) {
    if (VIDEO_PATH.test(location.pathname + location.search)) return "";
    let el = v;
    for (let i = 0; i < 8 && el; i++, el = el.parentElement) {
      const a = el.querySelector && el.querySelector("a[href]");
      if (a) { const u = new URL(a.href, location.href); if (VIDEO_PATH.test(u.pathname + u.search)) return u.href; }
      if (el.tagName === "A" && el.href && VIDEO_PATH.test(el.href)) return el.href;
    }
    return "";
  }

  async function download(quality) {
    const v = current;
    if (!v || bar.classList.contains("busy")) return;
    bar.classList.remove("ok", "err");
    bar.classList.add("busy");
    const lbl = root.querySelector(".lbl");
    lbl.textContent = "Đang gửi…";
    let res;
    try {
      res = await chrome.runtime.sendMessage({
        type: "download",
        pageUrl: location.href,
        src: v.currentSrc || v.src || (v.querySelector("source") || {}).src || "",
        linkUrl: hintLink(v),
        title: document.title,
        quality: quality || (await defaultQuality()),
        userAgent: navigator.userAgent,
      });
    } catch (e) {
      res = { ok: false, error: "Tiện ích vừa được cập nhật – hãy tải lại trang (F5)." };
    }
    bar.classList.remove("busy");
    if (res && res.ok) {
      bar.classList.add("ok");
      lbl.textContent = "Đã thêm ✓";
      toast("Đã gửi sang VidCatch – đang tải…", true);
    } else {
      bar.classList.add("err");
      lbl.textContent = "Lỗi";
      toast((res && res.error) || "Không gửi được.", false);
    }
    setTimeout(() => { resetState(); scheduleHide(1500); }, 2500);
  }

  let toastTimer = 0;
  function toast(text, ok) {
    ensureUI();
    toastEl.textContent = text;
    toastEl.classList.toggle("err", !ok);
    toastEl.classList.add("vis");
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => toastEl.classList.remove("vis"), 3500);
  }

  chrome.runtime.onMessage.addListener((msg) => {
    if (msg.type === "toast" && window === window.top) toast(msg.text, msg.ok);
  });
})();
