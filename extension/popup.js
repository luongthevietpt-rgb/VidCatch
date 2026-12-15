const $ = (id) => document.getElementById(id);

function fmtSize(n) {
  if (!n) return "";
  const u = ["B", "KB", "MB", "GB"];
  let i = 0;
  while (n >= 1024 && i < u.length - 1) { n /= 1024; i++; }
  return `${n.toFixed(n < 10 && i ? 1 : 0)} ${u[i]}`;
}

function showMsg(res) {
  const m = $("msg");
  m.className = "msg" + (res.ok ? "" : " err");
  m.textContent = res.ok ? (res.note || "Đã gửi sang VidCatch ✓") : res.error || "Lỗi";
  if (res.offline) $("warn").style.display = "block";
}

(async () => {
  const [tab] = await chrome.tabs.query({ active: true, currentWindow: true });
  const q = (await chrome.storage.local.get("quality")).quality || "best";
  $("quality").value = q;
  $("quality").onchange = () => chrome.storage.local.set({ quality: $("quality").value });

  chrome.runtime.sendMessage({ type: "ping" }).then((r) => {
    const on = r && r.ok;
    $("dot").className = "dot " + (on ? "on" : "off");
    $("stText").textContent = on ? "Đã kết nối" : "Chưa mở app";
    $("warn").style.display = on ? "none" : "block";
  });

  $("page").onclick = async () => {
    showMsg(await chrome.runtime.sendMessage({ type: "downloadUrl", tabId: tab.id, quality: $("quality").value }));
  };

  $("channel").onclick = async () => {
    const r = await chrome.runtime.sendMessage({ type: "channel", url: tab.url });
    if (r.ok) r.note = "Đã mở danh sách video của kênh trong VidCatch ✓";
    showMsg(r);
  };

  const list = await chrome.runtime.sendMessage({ type: "sniffed", tabId: tab.id });
  $("empty").style.display = list && list.length ? "none" : "block";
  for (const it of list || []) {
    const li = document.createElement("li");
    const k = document.createElement("span");
    k.className = "k";
    k.textContent = it.kind === "hls" ? "m3u8" : it.kind === "dash" ? "mpd" : it.kind;
    const u = document.createElement("span");
    u.className = "u";
    u.title = it.url;
    try {
      const p = new URL(it.url);
      u.textContent = p.hostname + p.pathname.slice(-60);
    } catch (_) { u.textContent = it.url; }
    const sz = document.createElement("span");
    sz.className = "sz";
    sz.textContent = fmtSize(it.size);
    const b = document.createElement("button");
    b.className = "btn ghost sm";
    b.textContent = "Tải";
    b.onclick = async () => showMsg(await chrome.runtime.sendMessage({
      type: "downloadUrl", tabId: tab.id, src: it.url, quality: $("quality").value,
    }));
    li.append(k, u, sz, b);
    $("list").appendChild(li);
  }
})();
