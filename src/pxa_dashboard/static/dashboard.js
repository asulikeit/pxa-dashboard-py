/* =====================================================================
   pxa-dashboard 화면 공통 키트
   상단 탭, 갱신 주기 선택, 상태 밴드, 스냅샷 폴링과 카운트다운을 맡는다.
   페이지는 자기 본문만 그리는 render() 를 넘긴다.

     const BOOT = __BOOT_JSON__;                 // 서버가 넣어 준다
     const state = { snap: null };               // 페이지 상태 (키트가 snap, fetchError, warming 을 채운다)
     const ui = PxaDashboard.start({
       boot: BOOT,
       state,
       name: "Redis Sentinel",                   // 브라우저 탭 제목 (생략하면 탭 이름)
       render(state) { ... },                    // 본문 그리기. 상태 밴드는 키트가 먼저 그린다
       issue(i, snap) { return "<li ...>" },     // (선택) 원인 한 줄 HTML
       documentTitle(level, snap) { ... },       // (선택) 브라우저 탭 제목
       refreshChoices: [[5, "5s", "5초"], ...],  // (선택) 갱신 주기 선택지
     });
     ui.renderAll();                             // 페이지 쪽 조작(필터 등) 후 다시 그리기

   필요한 DOM id: tabs, band, verdict-title, verdict-summary, issues, collected-at,
                  refresh-choices, notice, countdown, favicon
   스냅샷 규약: snap.collected_at(epoch 초), snap.verdict = {level|status, title, summary, issues[]}

   본문 HTML 조각 (dashboard.css 의 컴포넌트를 만든다. 문자열은 모두 이스케이프된다)
     const { ui } = PxaDashboard;
     ui.status("warn")                    -> <span class="status" data-s="warn">주의</span>
     ui.status("ok", "응답 12ms")          -> 글자를 바꿔서
     ui.meter(72, "warn", [80, 90])        -> 사용률 막대 (세 번째 값은 기준선 %)
     ui.tag("master", true)                -> 태그 (true 면 진하게)
     ui.sub("보조 설명")                    -> 회색 보조 줄 (빈 값이면 "")
     ui.emptyRow(4, "데이터 없음")          -> 표 전체 폭의 안내 행
     ui.WORD                               -> { ok: "정상", warn: "주의", crit: "이상", ... }
   ===================================================================== */
(function (global) {
  "use strict";

  const $ = (id) => document.getElementById(id);
  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const fmtInt = (v) => (v == null ? "-" : Number(v).toLocaleString("ko-KR"));
  const pad2 = (n) => String(n).padStart(2, "0");
  const fmtTime = (ts) => { const d = new Date(ts * 1000); return `${pad2(d.getHours())}:${pad2(d.getMinutes())}:${pad2(d.getSeconds())}`; };
  function fmtBytes(b) {
    if (b == null) return "-";
    const u = ["B", "KB", "MB", "GB", "TB", "PB"];
    let i = 0, v = b;
    while (v >= 1024 && i < u.length - 1) { v /= 1024; i++; }
    return `${v >= 100 || i === 0 ? v.toFixed(0) : v.toFixed(1)} ${u[i]}`;
  }
  function fmtAge(sec) {
    const s = Math.max(0, Math.floor(sec));
    if (s < 60) return `${s}s`;
    if (s < 3600) return `${Math.floor(s / 60)}m`;
    if (s < 86400) return `${Math.floor(s / 3600)}h ${Math.floor((s % 3600) / 60)}m`;
    return `${Math.floor(s / 86400)}d ${Math.floor((s % 86400) / 3600)}h`;
  }

  const TITLE_TAG = { ok: "정상", warn: "주의", crit: "장애", fail: "이상", unknown: "?" };
  const DEFAULT_CHOICES = [[5, "5s", "5초"], [10, "10s", "10초"], [30, "30s", "30초"], [60, "1m", "1분"]];

  /* ---------------- 모드 탭 ---------------- */
  function renderTabs(boot) {
    const tabs = boot.tabs || [];
    if (tabs.length < 2) return;            // 한 페이지만 켜져 있으면 탭을 그리지 않는다
    $("tabs").innerHTML = `<div class="tabs-inner">${tabs.map((t) =>
      `<a href="${esc(t.href)}" ${t.active ? 'aria-current="page"' : ""}>${esc(t.label)}</a>`).join("")}</div>`;
  }

  /* ---------------- 갱신 주기 선택 ---------------- */
  function renderRefreshChoices(boot, choices) {
    const opts = (choices && choices.length ? choices : DEFAULT_CHOICES).map((c) => c.slice());
    if (!opts.some(([s]) => s === boot.refreshSeconds)) {
      opts.push([boot.refreshSeconds, `${boot.refreshSeconds}s`, `${boot.refreshSeconds}초`]);
      opts.sort((a, b) => a[0] - b[0]);
    }
    $("refresh-choices").innerHTML = opts.map(([s, q, label]) =>
      `<a href="?refresh=${q}" ${s === boot.refreshSeconds ? 'aria-current="true"' : ""}>${label}</a>`
    ).join("");
    document.documentElement.style.setProperty("--refresh", `${boot.refreshSeconds}s`);
  }

  function restartCountdown() {
    const el = $("countdown");
    if (!el) return;
    el.classList.remove("run");
    void el.offsetWidth;          // 애니메이션 재시작
    el.classList.add("run");
  }

  function start(opts) {
    const boot = opts.boot;
    const state = opts.state || {};
    if (!("snap" in state)) state.snap = null;
    state.fetchError = null;
    state.warming = null;

    /* ---------------- 상태 밴드 ---------------- */
    function renderBand() {
      const snap = state.snap;
      const band = $("band");
      const issues = [];
      let level = "unknown", title = "상태를 불러오는 중", summary = state.warming || " ";

      if (snap) {
        const v = snap.verdict || {};
        level = v.level ?? v.status ?? "unknown";
        title = v.title ?? "";
        summary = v.summary ?? "";
        for (const i of v.issues || []) {
          issues.push(opts.issue ? opts.issue(i, snap) : `<li data-status="${esc(i.level ?? i.status)}">${esc(i.text)}</li>`);
        }
        if (snap.collected_at != null) {
          $("collected-at").textContent = fmtTime(snap.collected_at);
          $("collected-at").dateTime = new Date(snap.collected_at * 1000).toISOString();
        }
      }
      if (state.fetchError) {
        issues.unshift(`<li data-status="unknown">대시보드 서버에 연결할 수 없습니다 (${esc(state.fetchError)}). 마지막으로 받은 데이터를 표시합니다.</li>`);
      }

      band.dataset.status = level;
      $("verdict-title").textContent = title;
      $("verdict-summary").textContent = summary;
      $("issues").innerHTML = issues.join("");
      $("notice").textContent = boot.notice || "";

      document.title = opts.documentTitle
        ? opts.documentTitle(level, snap)
        : `[${TITLE_TAG[level] ?? "?"}] ${opts.name || boot.title}`;
      const color = getComputedStyle(band).getPropertyValue("--tone").trim() || "#888";
      $("favicon").href = "data:image/svg+xml," + encodeURIComponent(
        `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 16 16"><circle cx="8" cy="8" r="7" fill="${color}"/></svg>`);
    }

    function renderAll() {
      renderBand();
      if (opts.render) opts.render(state);
    }

    /* ---------------- 폴링 ---------------- */
    async function tick() {
      try {
        const res = await fetch(boot.snapshotUrl, { cache: "no-store" });
        if (!res.ok) throw new Error(`HTTP ${res.status}`);
        const body = await res.json();
        if (!body.success) throw new Error(`${body.code} ${body.message}`);
        state.fetchError = null;
        if (body.result == null) {
          state.warming = body.message;
        } else {
          state.warming = null;
          state.snap = body.result;
        }
      } catch (err) {
        state.fetchError = err.message || String(err);
      }
      renderAll();
      restartCountdown();
      // 첫 수집 전에는 빨리 다시 확인
      const next = state.snap ? boot.refreshSeconds : Math.min(boot.refreshSeconds, 2);
      setTimeout(tick, next * 1000);
    }

    renderTabs(boot);
    renderRefreshChoices(boot, opts.refreshChoices || boot.refreshChoices);
    renderAll();
    tick();
    return { renderAll, renderBand, state };
  }

  /* ---------- 본문 HTML 조각 ---------- */
  const WORD = Object.freeze({ ok: "정상", warn: "주의", crit: "이상", fail: "이상", unknown: "확인 불가" });
  const clampPct = (v) => Math.max(0, Math.min(100, Number(v) || 0));
  const ui = Object.freeze({
    WORD,
    status: (level, text) =>
      `<span class="status" data-s="${esc(level)}">${esc(text ?? WORD[level] ?? level)}</span>`,
    meter: (pct, level = "ok", marks = []) =>
      `<div class="meter"><i data-s="${esc(level)}" style="width:${clampPct(pct)}%"></i>${
        marks.filter((m) => m != null).map((m) => `<b style="left:${clampPct(m)}%"></b>`).join("")}</div>`,
    tag: (text, strong = false) => `<span class="tag${strong ? " strong" : ""}">${esc(text)}</span>`,
    sub: (text) => (text == null || text === "" ? "" : `<span class="sub">${esc(text)}</span>`),
    emptyRow: (colspan, text = "수집된 데이터가 없습니다.") =>
      `<tr><td colspan="${Number(colspan) || 1}" class="empty-row">${esc(text)}</td></tr>`,
  });

  global.PxaDashboard = { $, esc, fmtInt, pad2, fmtTime, fmtBytes, fmtAge, TITLE_TAG, ui, start, version: "0.133.1" };
})(window);
