HTML_PAGE = """<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>Real-Time Face Log In / Log Out Monitor</title>
  <style>
    :root {
      --primary: #16a085;
      --primary-dark: #0E7C66;
      --primary-hover: #27ae60;
      --danger: #B42318;
      --border: #CFE9DF;
      --border-strong: #7FC7AF;
      --text-dark: #0B3B31;
      --text-muted: #4B7A6E;
      --card-bg: #FFFFFF;
      --mint: #E8F8F2;
      --mint-mid: #D1F0E4;
      --mint-hover: #EEF9F4;
      --grid-alt: #F4FBF8;
      --selected-row: #CFEBDD;
      --in-bg: rgba(22, 160, 133, 0.14);
      --in-fg: #0E7C66;
      --in-bd: rgba(22, 160, 133, 0.42);
      --out-bg: rgba(180, 35, 24, 0.12);
      --out-fg: #B42318;
      --out-bd: rgba(180, 35, 24, 0.36);
    }
    * { box-sizing: border-box; margin: 0; padding: 0; }
    body {
      font-family: "Segoe UI", Inter, system-ui, -apple-system, Roboto, sans-serif;
      background: linear-gradient(135deg, #0E7C66 0%, #16a085 55%, #27ae60 100%);
      color: var(--text-dark);
      min-height: 100vh;
      padding: 24px;
    }
    .container { max-width: 1280px; margin: 0 auto; }
    header {
      display: flex;
      flex-wrap: wrap;
      justify-content: space-between;
      align-items: center;
      gap: 16px;
      margin-bottom: 24px;
      background: var(--card-bg);
      border: 1px solid var(--border);
      border-radius: 12px;
      padding: 18px 22px;
      box-shadow: 0 10px 28px rgba(5, 46, 38, 0.22);
    }
    .title-group h1 { font-size: 1.5rem; font-weight: 700; letter-spacing: -0.02em; color: var(--text-dark); }
    .title-group p { color: var(--text-muted); font-size: 0.9rem; margin-top: 4px; }
    .header-actions {
      display: flex;
      align-items: center;
      gap: 10px;
      flex-wrap: wrap;
    }
    .btn {
      background: var(--mint);
      color: var(--primary-dark);
      border: 1px solid var(--border-strong);
      padding: 8px 14px;
      border-radius: 8px;
      font-size: 0.84rem;
      font-weight: 600;
      cursor: pointer;
      transition: border-color 0.15s ease, background 0.15s ease;
    }
    .btn:hover { border-color: var(--primary); background: var(--mint-mid); }
    .btn-play {
      background: var(--primary);
      color: #FFFFFF;
      border: 1px solid var(--primary-dark);
      padding: 6px 12px;
      border-radius: 8px;
      font-size: 0.78rem;
      font-weight: 700;
      cursor: pointer;
      white-space: nowrap;
      transition: background 0.15s ease, transform 0.1s ease;
    }
    .btn-play:hover { background: var(--primary-hover); transform: translateY(-1px); }
    .btn-play:disabled {
      opacity: 0.5;
      cursor: not-allowed;
      transform: none;
    }
    .live-pill {
      display: inline-flex;
      align-items: center;
      gap: 8px;
      background: var(--mint);
      border: 1px solid var(--border-strong);
      color: var(--text-dark);
      padding: 8px 14px;
      border-radius: 999px;
      font-size: 0.85rem;
      font-weight: 600;
    }
    .dot {
      width: 9px; height: 9px; border-radius: 50%;
      background: var(--primary-hover);
      box-shadow: 0 0 10px var(--primary-hover);
      animation: pulse 1.8s infinite;
    }
    @keyframes pulse {
      0%, 100% { opacity: 1; transform: scale(1); }
      50% { opacity: 0.45; transform: scale(1.2); }
    }
    .stats {
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(190px, 1fr));
      gap: 14px;
      margin-bottom: 24px;
    }
    .stat-card {
      background: var(--card-bg);
      border: 1px solid var(--border);
      border-radius: 10px;
      padding: 18px;
      box-shadow: 0 8px 20px rgba(5, 46, 38, 0.14);
    }
    .stat-label { color: var(--text-muted); font-size: 0.8rem; font-weight: 600; text-transform: uppercase; letter-spacing: 0.05em; }
    .stat-val { font-size: 1.85rem; font-weight: 700; margin-top: 6px; color: var(--text-dark); }
    .stat-val.in { color: var(--in-fg); }
    .stat-val.out { color: var(--out-fg); }

    .grid {
      display: grid;
      grid-template-columns: 1.25fr 1.1fr;
      gap: 20px;
      align-items: start;
    }
    @media (max-width: 960px) { .grid { grid-template-columns: 1fr; } }

    .card {
      background: var(--card-bg);
      border: 1px solid var(--border);
      border-radius: 10px;
      overflow: hidden;
      box-shadow: 0 10px 24px rgba(5, 46, 38, 0.16);
    }
    .card-header {
      padding: 16px 20px;
      border-bottom: 1px solid var(--border);
      display: flex;
      justify-content: space-between;
      align-items: center;
      background: var(--mint-mid);
    }
    .card-header h2 { font-size: 1rem; font-weight: 700; color: var(--primary-dark); }
    .search-input {
      background: var(--card-bg);
      border: 1px solid var(--border-strong);
      color: var(--text-dark);
      padding: 7px 12px;
      border-radius: 8px;
      font-size: 0.85rem;
      outline: none;
      width: 200px;
    }
    .search-input:focus { border-color: var(--primary); }

    .user-list, .feed-list {
      max-height: 620px;
      overflow-y: auto;
      padding: 12px;
      display: flex;
      flex-direction: column;
      gap: 10px;
    }
    .user-row {
      display: grid;
      grid-template-columns: 54px 1fr auto;
      gap: 14px;
      align-items: center;
      background: var(--grid-alt);
      border: 1px solid var(--border);
      border-radius: 8px;
      padding: 12px;
      transition: transform 0.15s ease, border-color 0.2s ease, background 0.15s ease;
    }
    .user-row:hover {
      background: var(--selected-row);
      border-color: var(--border-strong);
    }
    .row-actions {
      display: flex;
      flex-direction: column;
      align-items: flex-end;
      gap: 7px;
    }
    .avatar {
      width: 54px; height: 54px; border-radius: 8px;
      object-fit: cover;
      background: var(--mint-mid);
      border: 1px solid var(--border-strong);
      display: flex; align-items: center; justify-content: center;
      font-weight: 700; color: var(--primary-dark); font-size: 1.05rem;
      flex-shrink: 0;
    }
    .user-name { font-weight: 700; font-size: 0.98rem; color: var(--text-dark); }
    .user-meta { color: var(--text-muted); font-size: 0.8rem; margin-top: 2px; }
    .times-row {
      display: flex; gap: 14px; margin-top: 7px; font-size: 0.82rem; color: var(--text-dark);
      flex-wrap: wrap; align-items: baseline;
    }
    .times-row span strong { color: var(--text-muted); font-weight: 600; }
    .spent-large {
      font-size: 1.08rem;
      font-weight: 700;
      color: var(--primary-dark);
      background: var(--mint);
      border: 1px solid var(--border-strong);
      padding: 2px 8px;
      border-radius: 6px;
    }

    .badge {
      padding: 6px 11px;
      border-radius: 999px;
      font-size: 0.74rem;
      font-weight: 700;
      letter-spacing: 0.04em;
      text-align: center;
      white-space: nowrap;
    }
    .badge.in { background: var(--in-bg); color: var(--in-fg); border: 1px solid var(--in-bd); }
    .badge.out { background: var(--out-bg); color: var(--out-fg); border: 1px solid var(--out-bd); }

    .feed-item {
      display: flex;
      align-items: center;
      gap: 12px;
      background: var(--grid-alt);
      border: 1px solid var(--border);
      border-radius: 8px;
      padding: 11px 13px;
    }
    .feed-item:hover {
      background: var(--mint-hover);
      border-color: var(--border-strong);
    }
    .feed-avatar {
      width: 42px; height: 42px; border-radius: 8px;
      object-fit: cover; background: var(--mint-mid);
      border: 1px solid var(--border-strong);
      display: flex; align-items: center; justify-content: center;
      font-weight: 700; font-size: 0.85rem; color: var(--primary-dark);
      flex-shrink: 0;
    }
    .feed-main { flex: 1; min-width: 0; }
    .feed-title { font-size: 0.94rem; font-weight: 700; color: var(--text-dark); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
    .feed-sub { font-size: 0.8rem; color: var(--text-muted); margin-top: 4px; display: flex; flex-wrap: wrap; align-items: baseline; gap: 8px; }
    .feed-sub strong { color: var(--text-dark); font-weight: 600; }
    .feed-spent-large {
      font-size: 1.06rem;
      font-weight: 700;
      color: var(--primary-dark);
      background: var(--mint);
      border: 1px solid var(--border-strong);
      padding: 1px 7px;
      border-radius: 6px;
    }
    .feed-actions { display: flex; align-items: center; gap: 8px; }
    .empty { text-align: center; color: var(--text-muted); padding: 36px 16px; font-size: 0.9rem; }

    .modal-backdrop {
      position: fixed;
      inset: 0;
      background: rgba(11, 59, 49, 0.72);
      backdrop-filter: blur(4px);
      display: none;
      align-items: center;
      justify-content: center;
      padding: 20px;
      z-index: 1000;
    }
    .modal-backdrop.open { display: flex; }
    .modal-box {
      width: 100%;
      max-width: 820px;
      background: var(--card-bg);
      border: 1px solid var(--border);
      border-radius: 12px;
      overflow: hidden;
      box-shadow: 0 24px 60px rgba(5, 46, 38, 0.45);
    }
    .modal-head {
      padding: 14px 18px;
      border-bottom: 1px solid var(--border);
      background: var(--mint-mid);
      display: flex;
      justify-content: space-between;
      align-items: center;
      gap: 12px;
    }
    .modal-title { font-size: 0.98rem; font-weight: 700; color: var(--primary-dark); }
    .modal-sub { font-size: 0.78rem; color: var(--text-muted); margin-top: 2px; }
    .modal-body { padding: 16px 18px; }
    video.player {
      width: 100%;
      max-height: 460px;
      background: #000;
      border-radius: 8px;
      display: block;
    }
    .rec-list {
      max-height: 420px;
      overflow-y: auto;
      display: flex;
      flex-direction: column;
      gap: 8px;
    }
    .rec-item {
      display: flex;
      justify-content: space-between;
      align-items: center;
      gap: 12px;
      background: var(--grid-alt);
      border: 1px solid var(--border);
      border-radius: 8px;
      padding: 10px 14px;
    }
    .rec-name { font-size: 0.88rem; font-weight: 600; color: var(--text-dark); word-break: break-all; }
    .rec-meta { font-size: 0.76rem; color: var(--text-muted); margin-top: 2px; }
  </style>
</head>
<body>
  <div class="container">
    <header>
      <div class="title-group">
        <h1>Real-Time Face Log In / Log Out Monitor</h1>
        <p>Live face scan updates • Auto-records camera stream from Log In to Log Out • Auto-play session video view</p>
      </div>
      <div class="header-actions">
        <button class="btn" id="openRecLibraryBtn" type="button">All Recordings</button>
        <div class="live-pill">
          <span class="dot" id="connDot"></span>
          <span id="connText">Connecting...</span>
        </div>
      </div>
    </header>

    <section class="stats">
      <div class="stat-card">
        <div class="stat-label">Users Seen Today</div>
        <div class="stat-val" id="statTotal">0</div>
      </div>
      <div class="stat-card">
        <div class="stat-label">Currently Logged In</div>
        <div class="stat-val in" id="statIn">0</div>
      </div>
      <div class="stat-card">
        <div class="stat-label">Logged Out</div>
        <div class="stat-val out" id="statOut">0</div>
      </div>
      <div class="stat-card">
        <div class="stat-label">Session Rows</div>
        <div class="stat-val" id="statEvents">0</div>
      </div>
    </section>

    <main class="grid">
      <section class="card">
        <div class="card-header">
          <h2>Users Status &amp; Timestamps</h2>
          <input class="search-input" id="searchInput" type="text" placeholder="Search name or ID..." />
        </div>
        <div class="user-list" id="userList">
          <div class="empty">Waiting for face scans...</div>
        </div>
      </section>

      <section class="card">
        <div class="card-header">
          <h2>Live Scan Stream</h2>
          <span style="font-size:0.78rem;color:var(--text-muted);font-weight:600;" id="lastUpdated">--:--:--</span>
        </div>
        <div class="feed-list" id="feedList">
          <div class="empty">No scan events yet.</div>
        </div>
      </section>
    </main>
  </div>

  <div class="modal-backdrop" id="videoModal" role="dialog" aria-modal="true">
    <div class="modal-box">
      <div class="modal-head">
        <div>
          <div class="modal-title" id="videoModalTitle">Session Recording</div>
          <div class="modal-sub" id="videoModalSub"></div>
        </div>
        <button class="btn" id="closeVideoModalBtn" type="button">Close</button>
      </div>
      <div class="modal-body">
        <video class="player" id="sessionVideoPlayer" controls muted autoplay playsinline></video>
      </div>
    </div>
  </div>

  <div class="modal-backdrop" id="libraryModal" role="dialog" aria-modal="true">
    <div class="modal-box">
      <div class="modal-head">
        <div>
          <div class="modal-title">Recorded Session Videos</div>
          <div class="modal-sub">Saved under recorded_sessions/YYYY-MM-DD/ (trimmed to In -> Out)</div>
        </div>
        <button class="btn" id="closeLibraryModalBtn" type="button">Close</button>
      </div>
      <div class="modal-body">
        <div class="rec-list" id="recordingsLibraryList">
          <div class="empty">Loading recordings...</div>
        </div>
      </div>
    </div>
  </div>

  <script>
    let latestUsers = [];
    let latestFeed = [];

    function initials(name, id) {
      const src = (name || id || "?").trim();
      return src.slice(0, 2).toUpperCase();
    }

    function avatarHtml(photoUrl, name, id, cls) {
      const init = initials(name, id);
      if (photoUrl) {
        return `<img class="${cls}" src="${photoUrl}" alt="${escapeHtml(name)}" onerror="this.outerHTML='<div class=\\'${cls}\\'>${init}</div>'" />`;
      }
      return `<div class="${cls}">${init}</div>`;
    }

    function parseHmsToSeconds(hms) {
      if (!hms || hms === "-") return null;
      const parts = String(hms).trim().split(":").map(Number);
      if (parts.length !== 3 || parts.some(n => Number.isNaN(n))) return null;
      return parts[0] * 3600 + parts[1] * 60 + parts[2];
    }

    function formatDurationFromTimes(loginTime, logoutTime, status) {
      const inSec = parseHmsToSeconds(loginTime);
      if (inSec === null) return "-";
      let outSec = parseHmsToSeconds(logoutTime);
      if (outSec === null) {
        if (status === "LOGGED_IN") {
          const now = new Date();
          outSec = now.getHours() * 3600 + now.getMinutes() * 60 + now.getSeconds();
        } else {
          return "-";
        }
      }
      const diff = Math.max(0, outSec - inSec);
      const h = String(Math.floor(diff / 3600)).padStart(2, "0");
      const m = String(Math.floor((diff % 3600) / 60)).padStart(2, "0");
      const s = String(diff % 60).padStart(2, "0");
      return `${h}:${m}:${s}`;
    }

    function openVideoModal(url, title, subText) {
      if (!url) return;
      const modal = document.getElementById("videoModal");
      const player = document.getElementById("sessionVideoPlayer");
      document.getElementById("videoModalTitle").textContent = title || "Session Recording";
      document.getElementById("videoModalSub").textContent = subText || url;
      modal.classList.add("open");
      player.muted = true;
      player.src = url;
      player.load();
      player.play().catch(() => {});
    }

    function closeVideoModal() {
      const modal = document.getElementById("videoModal");
      const player = document.getElementById("sessionVideoPlayer");
      player.pause();
      player.removeAttribute("src");
      player.load();
      modal.classList.remove("open");
    }

    function formatBytes(bytes) {
      if (!bytes || bytes <= 0) return "0 B";
      const units = ["B", "KB", "MB", "GB"];
      let i = 0;
      let val = bytes;
      while (val >= 1024 && i < units.length - 1) {
        val /= 1024;
        i++;
      }
      return `${val.toFixed(1)} ${units[i]}`;
    }

    async function openLibraryModal() {
      const modal = document.getElementById("libraryModal");
      const listEl = document.getElementById("recordingsLibraryList");
      listEl.innerHTML = `<div class="empty">Loading recordings...</div>`;
      modal.classList.add("open");

      try {
        const res = await fetch("/api/recordings", { cache: "no-store" });
        const data = await res.json();
        const items = Array.isArray(data.recordings) ? data.recordings : [];
        if (!items.length) {
          listEl.innerHTML = `<div class="empty">No recorded video files found yet.</div>`;
          return;
        }
        listEl.innerHTML = items.map(r => `
          <div class="rec-item">
            <div>
              <div class="rec-name">${escapeHtml(r.filename)}</div>
              <div class="rec-meta">${escapeHtml(r.modified_at || "")} • ${formatBytes(r.size_bytes)}</div>
            </div>
            <button class="btn-play" type="button" onclick="openVideoModal('${escapeAttr(r.url)}', '${escapeAttr(r.filename)}', '${escapeAttr(r.modified_at || "")}')">▶ Play</button>
          </div>
        `).join("");
      } catch (err) {
        listEl.innerHTML = `<div class="empty">Failed to load recordings.</div>`;
      }
    }

    function closeLibraryModal() {
      document.getElementById("libraryModal").classList.remove("open");
    }

    function renderStats(stats) {
      document.getElementById("statTotal").textContent = stats.total_users ?? 0;
      document.getElementById("statIn").textContent = stats.logged_in ?? 0;
      document.getElementById("statOut").textContent = stats.logged_out ?? 0;
      document.getElementById("statEvents").textContent = stats.total_events ?? 0;
    }

    function renderUsers() {
      const q = document.getElementById("searchInput").value.trim().toLowerCase();
      const filtered = latestUsers.filter(u =>
        !q ||
        String(u.name).toLowerCase().includes(q) ||
        String(u.enrollid).toLowerCase().includes(q)
      );

      const container = document.getElementById("userList");
      if (!filtered.length) {
        container.innerHTML = `<div class="empty">No matching users.</div>`;
        return;
      }

      container.innerHTML = filtered.map(u => {
        const isIn = u.status === "LOGGED_IN";
        const badgeClass = isIn ? "in" : "out";
        const badgeText = isIn ? "LOG IN" : "LOG OUT";
        const tempText = (u.temp_c !== null && u.temp_c !== undefined && u.temp_c !== "") ? ` • ${u.temp_c}°C` : "";
        const spentText = isIn
          ? formatDurationFromTimes(u.login_time, "-", u.status)
          : (u.duration_str && u.duration_str !== "-" ? u.duration_str : formatDurationFromTimes(u.login_time, u.logout_time, u.status));
        const recLabel = u.is_recording ? "▶ Play (Rec)" : "▶ Play Video";
        const subInfo = `${u.name} (#${u.enrollid}) • In: ${u.login_time || "-"} • Out: ${u.logout_time || "-"} • Spent: ${spentText}`;

        const playBtn = u.recording_url
          ? `<button class="btn-play" type="button" onclick="openVideoModal('${escapeAttr(u.recording_url)}', '${escapeAttr(u.name)} — ${escapeAttr(u.date)}', '${escapeAttr(subInfo)}')">${recLabel}</button>`
          : `<button class="btn-play" type="button" disabled title="No recording yet">No Video</button>`;

        return `
          <div class="user-row">
            ${avatarHtml(u.photo_url, u.name, u.enrollid, "avatar")}
            <div>
              <div class="user-name">${escapeHtml(u.name)}</div>
              <div class="user-meta">ID: ${escapeHtml(u.enrollid)} • ${escapeHtml(u.date)}${escapeHtml(tempText)}</div>
              <div class="times-row">
                <span><strong>Log In:</strong> ${escapeHtml(u.login_time || "-")}</span>
                <span><strong>Log Out:</strong> ${escapeHtml(u.logout_time || "-")}</span>
                <span><strong>Spent:</strong> <span class="spent-large">${escapeHtml(spentText)}</span></span>
              </div>
            </div>
            <div class="row-actions">
              <div class="badge ${badgeClass}">${badgeText}</div>
              ${playBtn}
            </div>
          </div>
        `;
      }).join("");
    }

    function renderFeed() {
      const container = document.getElementById("feedList");
      if (!latestFeed.length) {
        container.innerHTML = `<div class="empty">No scan events yet.</div>`;
        return;
      }

      container.innerHTML = latestFeed.map(ev => {
        const isLogin = ev.status === "LOGGED_IN";
        const badgeClass = isLogin ? "in" : "out";
        const label = isLogin ? "LOG IN" : "LOG OUT";
        const outDisplay = ev.logout_time && ev.logout_time !== "-" ? ev.logout_time : "-";
        const spentText = isLogin
          ? formatDurationFromTimes(ev.login_time, "-", ev.status)
          : (ev.duration_str && ev.duration_str !== "-" ? ev.duration_str : formatDurationFromTimes(ev.login_time, outDisplay, ev.status));
        const subInfo = `${ev.name} (#${ev.enrollid}) • ${ev.date} • In: ${ev.login_time || "-"} • Out: ${outDisplay} • Spent: ${spentText}`;
        const playBtn = ev.recording_url
          ? `<button class="btn-play" type="button" onclick="openVideoModal('${escapeAttr(ev.recording_url)}', '${escapeAttr(ev.name)} — ${escapeAttr(ev.date)}', '${escapeAttr(subInfo)}')">▶ Play</button>`
          : "";

        return `
          <div class="feed-item">
            ${avatarHtml(ev.photo_url, ev.name, ev.enrollid, "feed-avatar")}
            <div class="feed-main">
              <div class="feed-title">${escapeHtml(ev.name)} <span style="color:var(--text-muted);font-weight:500;">(#${escapeHtml(ev.enrollid)})</span></div>
              <div class="feed-sub">
                <span>${escapeHtml(ev.date)}</span>
                <span><strong>In:</strong> ${escapeHtml(ev.login_time || "-")}</span>
                <span><strong>Out:</strong> ${escapeHtml(outDisplay)}</span>
                <span><strong>Spent:</strong> <span class="feed-spent-large">${escapeHtml(spentText)}</span></span>
              </div>
            </div>
            <div class="feed-actions">
              ${playBtn}
              <div class="badge ${badgeClass}">${label}</div>
            </div>
          </div>
        `;
      }).join("");
    }

    function escapeHtml(str) {
      return String(str ?? "")
        .replace(/&/g, "&amp;")
        .replace(/</g, "&lt;")
        .replace(/>/g, "&gt;")
        .replace(/"/g, "&quot;");
    }

    function escapeAttr(str) {
      return escapeHtml(str).replace(/'/g, "&#39;");
    }

    function handlePayload(data) {
      if (data.stats) renderStats(data.stats);
      if (Array.isArray(data.users)) latestUsers = data.users;
      if (Array.isArray(data.feed)) latestFeed = data.feed;

      const now = new Date();
      document.getElementById("lastUpdated").textContent = now.toTimeString().slice(0, 8);
      renderUsers();
      renderFeed();
    }

    setInterval(() => {
      if (latestUsers.some(u => u.status === "LOGGED_IN")) renderUsers();
      if (latestFeed.some(ev => ev.status === "LOGGED_IN")) renderFeed();
    }, 1000);

    document.getElementById("searchInput").addEventListener("input", renderUsers);
    document.getElementById("closeVideoModalBtn").addEventListener("click", closeVideoModal);
    document.getElementById("openRecLibraryBtn").addEventListener("click", openLibraryModal);
    document.getElementById("closeLibraryModalBtn").addEventListener("click", closeLibraryModal);

    document.getElementById("videoModal").addEventListener("click", (e) => {
      if (e.target.id === "videoModal") closeVideoModal();
    });
    document.getElementById("libraryModal").addEventListener("click", (e) => {
      if (e.target.id === "libraryModal") closeLibraryModal();
    });

    function connectStream() {
      const dot = document.getElementById("connDot");
      const txt = document.getElementById("connText");
      const es = new EventSource("/events");

      es.onopen = () => {
        dot.style.background = "#27ae60";
        dot.style.boxShadow = "0 0 10px #27ae60";
        txt.textContent = "Live Connected";
      };

      es.onmessage = (e) => {
        try {
          const data = JSON.parse(e.data);
          handlePayload(data);
        } catch (err) {
          console.error("SSE parse error:", err);
        }
      };

      es.onerror = () => {
        dot.style.background = "#B42318";
        dot.style.boxShadow = "0 0 10px #B42318";
        txt.textContent = "Reconnecting...";
      };
    }

    connectStream();
  </script>
</body>
</html>
"""