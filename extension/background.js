// VidCatch – service worker: bắt link media, chuyển lệnh tải sang ứng dụng Windows.
const APP = "http://127.0.0.1:47821";
const MAX_PER_TAB = 40;

const MEDIA_TYPES = [
  [/mpegurl/i, "hls"],
  [/dash\+xml/i, "dash"],
  [/^video\/(?!mp2t)/i, "video"],
  [/^audio\//i, "audio"],
];
const MEDIA_EXT = [
  [/\.m3u8(\?|$)/i, "hls"],
  [/\.mpd(\?|$)/i, "dash"],
  [/\.(mp4|webm|m4v|mov|mkv|flv)(\?|$)/i, "video"],
  [/\.(mp3|m4a|aac|ogg|opus|wav)(\?|$)/i, "audio"],
];
// Bỏ qua các mảnh nhỏ / máy chủ luồng không tải trực tiếp được.
const SKIP = /(\.ts|\.m4s|\.aac\?.*seg|\/seg-\d+|googlevideo\.com\/videoplayback|\/range\/\d)/i;

const key = (tabId) => `tab_${tabId}`;

async function getSniffed(tabId) {
  const k = key(tabId);
  const r = await chrome.storage.session.get(k);
  return r[k] || [];
}

async function setBadge(tabId, n) {
  try {
    await chrome.action.setBadgeBackgroundColor({ tabId, color: "#0b57d0" });
    await chrome.action.setBadgeText({ tabId, text: n ? String(n) : "" });
  } catch (_) {}
}

// Hàng đợi ghi tránh tranh chấp giữa nhiều request cùng lúc
let writeChain = Promise.resolve();
function addSniffed(tabId, item) {
  writeChain = writeChain.then(async () => {
    const list = await getSniffed(tabId);
    if (list.some((x) => x.url === item.url)) return;
    list.unshift(item);
    list.length = Math.min(list.length, MAX_PER_TAB);
    await chrome.storage.session.set({ [key(tabId)]: list });
    setBadge(tabId, list.length);
  }).catch(() => {});
}

function header(headers, name) {
  const h = (headers || []).find((x) => x.name.toLowerCase() === name);
  return h ? h.value : "";
}

chrome.webRequest.onResponseStarted.addListener(
  (d) => {
    if (d.tabId < 0 || !/^https?:/i.test(d.url) || SKIP.test(d.url)) return;
    const ctype = header(d.responseHeaders, "content-type").toLowerCase();
    let kind = "";
    for (const [re, k] of MEDIA_TYPES) if (re.test(ctype)) { kind = k; break; }
    if (!kind) for (const [re, k] of MEDIA_EXT) if (re.test(d.url)) { kind = k; break; }
    if (!kind) return;
    if (/mp2t|image\//.test(ctype)) return;
    let size = parseInt(header(d.responseHeaders, "content-length")) || 0;
    const range = header(d.responseHeaders, "content-range"); // bytes 0-1/12345
    if (range && range.includes("/")) size = parseInt(range.split("/")[1]) || size;
    if ((kind === "video" || kind === "audio") && size && size < 300 * 1024) return; // quảng cáo/ảnh nhỏ
    addSniffed(d.tabId, { url: d.url, kind, size, ctype, time: Date.now() });
  },
  { urls: ["<all_urls>"], types: ["media", "xmlhttprequest", "other", "object"] },
  ["responseHeaders"]
);

// Xóa danh sách khi chuyển trang
chrome.tabs.onUpdated.addListener((tabId, info) => {
  if (info.url) {
    chrome.storage.session.remove(key(tabId));
    setBadge(tabId, 0);
  }
});
chrome.tabs.onRemoved.addListener((tabId) => chrome.storage.session.remove(key(tabId)));

async function call(path, body) {
  const ctrl = new AbortController();
  const t = setTimeout(() => ctrl.abort(), 4000);
  try {
    const res = await fetch(APP + path, {
      method: body ? "POST" : "GET",
      headers: body ? { "Content-Type": "application/json" } : {},
      body: body ? JSON.stringify(body) : undefined,
      signal: ctrl.signal,
    });
    const data = await res.json().catch(() => ({}));
    if (!res.ok || data.ok === false) return { ok: false, error: data.error || `Lỗi ${res.status}` };
    return data;
  } catch (e) {
    return { ok: false, offline: true, error: "Chưa mở ứng dụng VidCatch trên máy tính." };
  } finally {
    clearTimeout(t);
  }
}

async function getQuality() {
  const r = await chrome.storage.local.get("quality");
  return r.quality || "best";
}

async function sendDownload({ tabId, tabUrl, pageUrl, src, linkUrl, title, quality, userAgent, onlyUrl }) {
  const sniffed = onlyUrl ? [] : tabId != null ? await getSniffed(tabId) : [];
  return call("/download", {
    pageUrl: pageUrl || tabUrl || "",
    src: src || "",
    linkUrl: linkUrl || "",
    sniffed,
    title: title || "",
    referer: tabUrl || pageUrl || "",
    userAgent: userAgent || navigator.userAgent,
    quality: quality || (await getQuality()),
  });
}

chrome.runtime.onMessage.addListener((msg, sender, reply) => {
  (async () => {
    if (msg.type === "download") {
      const tab = sender.tab || {};
      reply(await sendDownload({
        tabId: tab.id, tabUrl: tab.url, pageUrl: msg.pageUrl || sender.url, src: msg.src,
        linkUrl: msg.linkUrl, title: msg.title || tab.title, quality: msg.quality, userAgent: msg.userAgent,
      }));
    } else if (msg.type === "downloadUrl") {
      // từ popup: tải 1 link media cụ thể hoặc cả trang
      const tab = await chrome.tabs.get(msg.tabId).catch(() => ({}));
      reply(await sendDownload({
        tabId: msg.tabId, tabUrl: tab.url, pageUrl: msg.pageUrl || tab.url, src: msg.src,
        title: tab.title, quality: msg.quality, onlyUrl: !!msg.src,
      }));
    } else if (msg.type === "channel") {
      reply(await call("/channel", { url: msg.url }));
    } else if (msg.type === "ping") {
      reply(await call("/ping"));
    } else if (msg.type === "sniffed") {
      reply(await getSniffed(msg.tabId));
    } else if (msg.type === "jobs") {
      reply(await call("/jobs"));
    }
  })();
  return true; // trả lời bất đồng bộ
});

// Menu chuột phải
chrome.runtime.onInstalled.addListener(() => {
  chrome.contextMenus.removeAll(() => {
    chrome.contextMenus.create({ id: "vc-media", title: "Tải video này bằng VidCatch", contexts: ["video", "audio"] });
    chrome.contextMenus.create({ id: "vc-link", title: "Tải video từ link này bằng VidCatch", contexts: ["link"] });
    chrome.contextMenus.create({ id: "vc-page", title: "Tải video trên trang này bằng VidCatch", contexts: ["page"] });
    chrome.contextMenus.create({ id: "vc-channel", title: "Tải TẤT CẢ video của kênh / playlist này", contexts: ["page", "link"] });
  });
});

chrome.contextMenus.onClicked.addListener(async (info, tab) => {
  let res;
  if (info.menuItemId === "vc-channel") {
    res = await call("/channel", { url: info.linkUrl || info.pageUrl });
    if (res.ok) res.note = "Đã mở danh sách video trong VidCatch ✓";
  } else if (info.menuItemId === "vc-link") {
    res = await sendDownload({ tabId: null, tabUrl: tab && tab.url, pageUrl: info.linkUrl, onlyUrl: true });
  } else {
    res = await sendDownload({
      tabId: tab && tab.id, tabUrl: tab && tab.url, pageUrl: info.frameUrl || info.pageUrl,
      src: info.srcUrl, title: tab && tab.title,
    });
  }
  if (tab && tab.id != null) {
    chrome.tabs.sendMessage(tab.id, { type: "toast", ok: res.ok, text: res.ok ? (res.note || "Đã gửi sang VidCatch ✓") : res.error })
      .catch(() => {});
  }
});
