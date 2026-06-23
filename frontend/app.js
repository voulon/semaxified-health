/* ============================================================
   Sleep Quality Advisor — Frontend App
   Vanilla JS + Chart.js. Talks to the FastAPI backend.
   ============================================================ */
(() => {
  "use strict";

  // ---- Config -------------------------------------------------------------
  // Backend runs per FRONTEND_INSTRUCTION.md at 127.0.0.1:8080.
  // Allow override via ?api=http://host:port for flexibility.
  const API = new URLSearchParams(location.search).get("api") || "http://127.0.0.1:8080";

  // ---- Tiny DOM helpers ---------------------------------------------------
  const $ = (sel, root = document) => root.querySelector(sel);
  const $$ = (sel, root = document) => [...root.querySelectorAll(sel)];
  const el = (tag, attrs = {}, ...kids) => {
    const n = document.createElement(tag);
    for (const [k, v] of Object.entries(attrs)) {
      if (k === "class") n.className = v;
      else if (k === "html") n.innerHTML = v;
      else if (k === "text") n.textContent = v;
      else if (k.startsWith("on") && typeof v === "function") n.addEventListener(k.slice(2), v);
      else if (v != null) n.setAttribute(k, v);
    }
    for (const kid of kids.flat()) {
      if (kid == null || kid === false) continue;
      n.append(kid.nodeType ? kid : document.createTextNode(String(kid)));
    }
    return n;
  };

  // ---- Toast --------------------------------------------------------------
  const toastStack = $("#toastStack");
  const toast = (msg, type = "") => {
    const t = el("div", { class: `toast ${type}`, text: msg });
    toastStack.append(t);
    setTimeout(() => { t.style.opacity = "0"; t.style.transform = "translateY(8px)"; t.style.transition = "all .3s"; }, 3200);
    setTimeout(() => t.remove(), 3600);
  };

  // ---- API client ---------------------------------------------------------
  const api = {
    async _fetch(path, opts = {}) {
      const res = await fetch(`${API}${path}`, {
        headers: { "Content-Type": "application/json" },
        ...opts,
      });
      let body = null;
      const ct = res.headers.get("content-type") || "";
      if (ct.includes("application/json")) body = await res.json();
      else body = { error: await res.text().catch(() => "") };
      if (!res.ok) {
        const detail = body?.detail || body?.error || res.statusText;
        const err = new Error(typeof detail === "string" ? detail : JSON.stringify(detail));
        err.status = res.status; err.body = body;
        throw err;
      }
      return body;
    },
    health: () => api._fetch("/api/health"),
    metrics: (days = 7, baseline = null) => {
      const p = new URLSearchParams({ days: String(days) });
      if (baseline != null) p.set("baseline_target", String(baseline));
      return api._fetch(`/api/metrics?${p}`);
    },
    getProfile: () => api._fetch("/api/profile"),
    updateProfile: (updates) => api._fetch("/api/profile", { method: "POST", body: JSON.stringify({ updates }) }),
    advise: (baseline = null) =>
      api._fetch("/api/advise", { method: "POST", body: JSON.stringify(baseline != null ? { baseline_sleep_target: baseline } : {}) }),
    chat: (sessionId, message, baseline = null) =>
      api._fetch("/api/chat", { method: "POST", body: JSON.stringify({ session_id: sessionId, message, ...(baseline != null ? { baseline_sleep_target: baseline } : {}) }) }),
    resetChat: (sessionId) =>
      api._fetch("/api/chat/reset", { method: "POST", body: JSON.stringify({ session_id: sessionId }) }),
  };

  // ---- State --------------------------------------------------------------
  const state = {
    view: "dashboard",
    metrics: null,
    profile: null,
    sessionId: null,
    charts: {},
    days: 7,
  };

  const newSessionId = () => "web-" + Math.random().toString(36).slice(2, 10);

  // ---- Formatters ---------------------------------------------------------
  const fmtH = (n) => (n == null ? "—" : `${Number(n).toFixed(2)}h`);
  const fmtNum = (n, d = 1) => (n == null ? "—" : Number(n).toFixed(d));
  const fmtPct = (n, d = 1) => (n == null ? "—" : `${(Number(n) * 100).toFixed(d)}%`);
  const fmtInt = (n) => (n == null ? "—" : Math.round(Number(n)).toLocaleString());
  const deltaClass = (v, goodWhenNegative = true) => {
    if (v == null || Math.abs(v) < 1e-9) return "good";
    const neg = v < 0;
    return goodWhenNegative === neg ? "good" : "bad";
  };
  const deltaLabel = (v, suffix = "h", goodWhenNegative = true) => {
    if (v == null) return "";
    const sign = v > 0 ? "+" : "";
    const cls = deltaClass(v, goodWhenNegative);
    return `<span class="delta-pill ${cls}">${sign}${v.toFixed(2)}${suffix}</span>`;
  };

  // ---- Chart theme --------------------------------------------------------
  const chartTheme = () => ({
    color: "#9aa0c9",
    font: { family: "Inter, system-ui, sans-serif", size: 12 },
    grid: { color: "#ffffff10" },
    ticks: { color: "#5b6088" },
    legend: { labels: { color: "#9aa0c9", boxWidth: 10, boxHeight: 10, padding: 14 } },
  });
  const GRAD = (ctx, c1, c2) => {
    const g = ctx.createLinearGradient(0, 0, 0, 220);
    g.addColorStop(0, c1); g.addColorStop(1, c2); return g;
  };

  // ============================================================
  //  RENDER: Dashboard
  // ============================================================
  function renderDashboard(m) {
    renderHero(m);
    renderSRI(m);
    renderStages(m);
    renderIndicators(m);
    renderResearch(m);
  }

  function renderHero(m) {
    const card = $("#heroCard");
    const t = m.target_date_metrics;
    const debt = m.deterministic_indicators.accumulated_sleep_debt_hours;
    const pct = Math.min(100, Math.max(0, (t.actual_asleep_hours / t.dynamic_target_hours) * 100));
    const targetPct = (t.dynamic_target_hours / (t.dynamic_target_hours * 1.25 || 1)) * 100;

    card.innerHTML = "";
    card.append(
      el("div", { class: "hero-inner" },
        el("div", { class: "hero-label" }, "Last Night — ", el("span", { text: t.date || "" })),
        el("div", { class: "hero-big" },
          el("span", { class: "num", text: t.actual_asleep_hours.toFixed(2) }),
          el("span", { class: "unit", text: "hours asleep" }),
        ),
        el("div", { class: "hero-target" },
          "Target ", el("b", { text: fmtH(t.dynamic_target_hours) }),
          " · In bed ", el("b", { text: fmtH(t.session_in_bed_hours) }),
          " · Awake ", el("b", { text: fmtH(t.awake_hours) }),
          el("span", { html: deltaLabel(t.duration_delta_hours, "h", true) }),
        ),
        el("div", { class: "hero-bar" },
          el("div", { class: "fill", style: `width:${pct}%` }),
          el("div", { class: "target-tick", style: `left:${targetPct}%`, title: "Dynamic target" }),
        ),
        el("div", { class: "hero-meta" },
          metaItem("Sleep debt", fmtH(debt)),
          metaItem("Activity fatigue +", fmtH(m.deterministic_indicators.activity_fatigue_extension_hours)),
          metaItem("7-day avg", fmtH(m.deterministic_indicators.rolling_average_sleep_hours)),
          metaItem("Prior-day active", `${fmtInt(m.deterministic_indicators.prior_day_active_minutes)} min`),
        ),
      )
    );
  }

  const metaItem = (k, v) => el("div", { class: "meta-item" }, el("span", { class: "k", text: k }), el("span", { class: "v", text: v }));

  function renderSRI(m) {
    const card = $("#sriCard");
    const sri = m.target_date_metrics.sleep_regularity_index_proxy;
    const q = m.calculated_research_statistics.windred_2024_mortality.sri_quintile;
    card.innerHTML = "";
    const wrap = el("div", { class: "gauge-wrap" });
    card.append(
      el("div", { class: "hero-label", style: "margin-bottom:14px", text: "Sleep Regularity Index" }),
      wrap,
      el("div", { class: "gauge-quintile", text: q || "—" }),
    );

    const ctx = el("canvas", { width: 200, height: 200 });
    wrap.append(ctx);
    if (state.charts.sri) state.charts.sri.destroy();
    state.charts.sri = new Chart(ctx, {
      type: "doughnut",
      data: {
        datasets: [{
          data: [sri, 100 - sri],
          backgroundColor: [(c) => GRAD(c.chart.ctx, "#22d3ee", "#a855f7"), "#ffffff0a"],
          borderWidth: 0,
          circumference: 270,
          rotation: 225,
        }],
      },
      options: {
        cutout: "78%",
        plugins: { legend: { display: false }, tooltip: { enabled: false } },
        animation: { animateRotate: true, duration: 900 },
      },
    });
    // center label overlay
    wrap.append(
      el("div", { class: "gauge-center" },
        el("div", { class: "gauge-num", text: fmtNum(sri, 1) }),
        el("div", { class: "gauge-cap", text: "SRI / 100" }),
      )
    );
  }

  function renderStages(m) {
    const grid = $("#stagesGrid");
    grid.innerHTML = "";
    const s = m.sleep_stages;
    const rows = [
      { name: "Deep Sleep", ratio: s.deep_sleep_ratio, target: s.deep_sleep_ratio_target, delta: s.deep_sleep_delta, color: "#22d3ee" },
      { name: "REM Sleep", ratio: s.rem_sleep_ratio, target: s.rem_sleep_ratio_target, delta: s.rem_sleep_delta, color: "#a855f7" },
      { name: "Awake", ratio: s.awake_ratio, target: s.awake_ratio_target, delta: s.awake_ratio_delta, color: "#fbbf24", goodWhenNegative: true },
    ];
    for (const r of rows) {
      const actPct = (r.ratio * 100);
      const tgtPct = (r.target * 100);
      const fillPct = Math.min(100, actPct);
      grid.append(
        el("div", { class: "stage-card" },
          el("div", { class: "stage-head" },
            el("span", { class: "stage-name" }, el("span", { class: "stage-dot", style: `background:${r.color}` }), r.name),
            el("span", { class: "stage-pct", text: fmtPct(r.ratio, 1) }),
          ),
          el("div", { class: "stage-tgt", html: `Target ${fmtPct(r.target, 1)} ${deltaLabel(r.delta, "", r.goodWhenNegative ?? false)}` }),
          el("div", { class: "stage-bar" },
            el("div", { class: "seg", style: `width:${fillPct}%;background:${r.color}` }),
          ),
        )
      );
    }
  }

  function renderIndicators(m) {
    const grid = $("#indicatorsGrid");
    grid.innerHTML = "";
    const d = m.deterministic_indicators;
    const rows = [
      { k: "Accumulated Sleep Debt", v: fmtH(d.accumulated_sleep_debt_hours), sub: "Rolling shortfall vs. target" },
      { k: "Activity Fatigue Extension", v: fmtH(d.activity_fatigue_extension_hours), sub: "Added to tonight's target" },
      { k: "Prior-Day Active Minutes", v: `${fmtInt(d.prior_day_active_minutes)} min`, sub: "24h before sleep onset" },
      { k: "Prior-Day Calories", v: fmtInt(d.prior_day_calories_burned), sub: " kcal burned" },
      { k: "Rolling Average Sleep", v: fmtH(d.rolling_average_sleep_hours), sub: "Across the query window" },
    ];
    for (const r of rows) {
      grid.append(el("div", { class: "ind-card" }, el("div", { class: "ind-k", text: r.k }), el("div", { class: "ind-v", text: r.v }), el("div", { class: "ind-sub", text: r.sub })));
    }
  }

  function renderResearch(m) {
    const grid = $("#researchGrid");
    grid.innerHTML = "";
    const r = m.calculated_research_statistics;
    const cards = [
      {
        tag: "Cognitive", title: "Van Dongen 2003 — PVT Lapses",
        stats: [
          ["Predicted PVT lapses", fmtNum(r.van_dongen_2003_cognitive.predicted_pvt_lapses)],
          ["Increase in lapses", fmtNum(r.van_dongen_2003_cognitive.increase_in_lapses)],
          ["TSD-equivalent deprivation", `${fmtNum(r.van_dongen_2003_cognitive.tsd_equivalent_deprivation_days)} days`],
        ],
      },
      {
        tag: "Mortality", title: "Windred 2024 — Sleep Regularity",
        stats: [
          ["SRI score", fmtNum(r.windred_2024_mortality.sri_score)],
          ["Quintile", r.windred_2024_mortality.sri_quintile],
          ["All-cause mortality", r.windred_2024_mortality.all_cause_mortality_reduction],
          ["Cardiometabolic", r.windred_2024_mortality.cardiometabolic_mortality_reduction],
        ],
        note: r.windred_2024_mortality.optimal_sri_comparison_benefit,
      },
      {
        tag: "Body Comp", title: "Nedeltcheva 2010 — Fat Loss",
        stats: [
          ["Fat loss efficiency", `${fmtNum(r.nedeltcheva_2010_body_composition.fat_loss_efficiency_percent)}%`],
          ["Muscle loss multiplier", `×${fmtNum(r.nedeltcheva_2010_body_composition.muscle_loss_penalty_multiplier, 2)}`],
        ],
        note: r.nedeltcheva_2010_body_composition.optimal_benefit_statement,
      },
      {
        tag: "Endocrine", title: "Leproult 2011 — Testosterone",
        stats: [
          ["Prediction", r.leproult_2011_endocrine.testosterone_drop_prediction],
          ["Aging equivalence", r.leproult_2011_endocrine.aging_equivalence],
        ],
      },
      {
        tag: "Immune", title: "Prather 2015 — Viral Susceptibility",
        stats: [
          ["Susceptibility multiplier", `×${fmtNum(r.prather_2015_immune.viral_susceptibility_multiplier, 2)}`],
          ["Infection risk increase", `${fmtNum(r.prather_2015_immune.infection_risk_increase_percent)}%`],
        ],
      },
      {
        tag: "Athletic", title: "Mah 2011 — Motor & Sprint",
        stats: [
          ["Fine motor accuracy boost", `${fmtNum(r.mah_2011_athletic.predicted_fine_motor_accuracy_boost_percent)}%`],
          ["Sprint speed boost", `${fmtNum(r.mah_2011_athletic.predicted_sprint_speed_boost_percent)}%`],
        ],
      },
    ];
    for (const c of cards) {
      const stats = c.stats.map(([k, v]) => el("div", { class: "r-stat" }, el("span", { class: "k", text: k }), el("span", { class: "v", text: String(v) })));
      grid.append(
        el("div", { class: "research-card" },
          el("span", { class: "r-tag", text: c.tag }),
          el("div", { class: "r-title", text: c.title }),
          el("div", { class: "r-stats" }, ...stats),
          c.note ? el("div", { class: "r-note", text: c.note }) : null,
        )
      );
    }
  }

  // ============================================================
  //  RENDER: Profile
  // ============================================================
  function renderProfile(p) {
    const c = p.user_constraints || {};
    const g = p.active_habit_goals || {};
    const constraints = [
      { id: "weekday_wakeup_time", label: "Weekday wake time", value: c.weekday_wakeup_time, type: "time" },
      { id: "weekend_wakeup_time", label: "Weekend wake time", value: c.weekend_wakeup_time, type: "time" },
      { id: "earliest_bedtime", label: "Earliest bedtime", value: c.earliest_bedtime, type: "time" },
      { id: "latest_bedtime", label: "Latest bedtime", value: c.latest_bedtime, type: "time" },
    ];
    const cForm = $("#constraintsForm");
    cForm.innerHTML = "";
    for (const f of constraints) {
      cForm.append(el("div", { class: "field" },
        el("label", { text: f.label }),
        el("input", { class: "input", type: f.type, id: `c_${f.id}`, value: f.value ?? "" }),
      ));
    }

    const goals = [
      { id: "target_sleep_regularity_index", label: "Target SRI", value: g.target_sleep_regularity_index, type: "number", step: "0.1" },
      {
        id: "sleep_extension_strategy", label: "Sleep extension strategy", value: g.sleep_extension_strategy,
        type: "select", options: ["gradual", "moderate", "intensive"],
      },
      { id: "weekend_catchup_allowed", label: "Weekend catch-up allowed", value: g.weekend_catchup_allowed, type: "checkbox" },
    ];
    const gForm = $("#goalsForm");
    gForm.innerHTML = "";
    for (const f of goals) {
      if (f.type === "select") {
        gForm.append(el("div", { class: "field" },
          el("label", { text: f.label }),
          el("div", { class: "select-wrap" },
            el("select", { class: "input", id: `g_${f.id}` },
              ...f.options.map(o => el("option", { value: o, selected: o === f.value ? "selected" : null, text: o })),
            ),
          ),
        ));
      } else if (f.type === "checkbox") {
        gForm.append(el("div", { class: "field" },
          el("label", { text: f.label }),
          el("input", { class: "input", type: "checkbox", id: `g_${f.id}`, ...(f.value ? { checked: "checked" } : {}), style: "width:auto;height:18px" }),
        ));
      } else {
        gForm.append(el("div", { class: "field" },
          el("label", { text: f.label }),
          el("input", { class: "input", type: f.type, id: `g_${f.id}`, value: f.value ?? "", step: f.step }),
        ));
      }
    }

    $("#preferencesInput").value = (p.user_preferences || []).join("\n");

    const dec = $("#decisionsList");
    dec.innerHTML = "";
    if (!p.active_decisions?.length) {
      dec.append(el("p", { class: "muted", text: "None recorded." }));
    } else {
      for (const d of p.active_decisions) dec.append(el("div", { class: "decision-chip", text: typeof d === "string" ? d : JSON.stringify(d) }));
    }
  }

  function collectProfileUpdates() {
    const updates = { user_constraints: {}, active_habit_goals: {} };
    const cIds = ["weekday_wakeup_time", "weekend_wakeup_time", "earliest_bedtime", "latest_bedtime"];
    for (const id of cIds) {
      const v = $(`#c_${id}`).value;
      if (v) updates.user_constraints[id] = v;
    }
    const num = $(`#g_target_sleep_regularity_index`).value;
    if (num !== "") updates.active_habit_goals.target_sleep_regularity_index = parseFloat(num);
    updates.active_habit_goals.sleep_extension_strategy = $(`#g_sleep_extension_strategy`).value;
    updates.active_habit_goals.weekend_catchup_allowed = $(`#g_weekend_catchup_allowed`).checked;
    const prefs = $("#preferencesInput").value.split("\n").map(s => s.trim()).filter(Boolean);
    updates.user_preferences = prefs;
    return updates;
  }

  async function saveProfile() {
    const btn = $("#saveProfileBtn");
    btn.disabled = true; btn.textContent = "Saving…";
    try {
      const updates = collectProfileUpdates();
      const updated = await api.updateProfile(updates);
      state.profile = updated;
      renderProfile(updated);
      $("#profileSavedMsg").textContent = "Saved ✓";
      setTimeout(() => $("#profileSavedMsg").textContent = "", 2500);
      toast("Profile updated", "ok");
    } catch (e) {
      toast(`Save failed: ${e.message}`, "err");
    } finally {
      btn.disabled = false; btn.textContent = "Save Profile";
    }
  }

  // ============================================================
  //  RENDER: Advisor + Chat
  // ============================================================
  async function generateAdvice() {
    const btn = $("#adviseBtn");
    const baseline = parseFloat($("#baselineInput").value) || null;
    btn.disabled = true; btn.textContent = "Thinking…";
    $("#adviceBox").innerHTML = '<span class="muted">Querying the model…</span>';
    $("#updatesBadge").classList.add("hidden");
    try {
      const res = await api.advise(baseline);
      state.sessionId = newSessionId(); // advise starts a fresh conversation context
      state.metrics = res.metrics;
      renderDashboard(res.metrics);
      state.profile = res.current_profile;
      $("#adviceBox").textContent = res.advice || "No advice returned.";
      addChat("bot", res.advice);
      if (res.updates_applied) {
        $("#updatesBadge").classList.remove("hidden");
        toast("Advisor applied profile updates", "ok");
      }
    } catch (e) {
      $("#adviceBox").textContent = `Error: ${e.message}`;
      toast(`Advise failed: ${e.message}`, "err");
    } finally {
      btn.disabled = false; btn.textContent = "✦ Generate Advice";
    }
  }

  const addChat = (who, text) => {
    const log = $("#chatLog");
    if (log.querySelector(".muted.center")) log.innerHTML = "";
    log.append(el("div", { class: `msg ${who}`, text }));
    log.scrollTop = log.scrollHeight;
  };

  async function sendChat(e) {
    e.preventDefault();
    const input = $("#chatMessage");
    const msg = input.value.trim();
    if (!msg) return;
    if (!state.sessionId) { toast("Generate advice first to start a session.", ""); return; }
    addChat("user", msg);
    input.value = "";
    const sendBtn = $("#chatForm button");
    sendBtn.disabled = true;
    try {
      const baseline = parseFloat($("#baselineInput").value) || null;
      const res = await api.chat(state.sessionId, msg, baseline);
      addChat("bot", res.advice);
      state.profile = res.current_profile;
      if (res.updates_applied) toast("Advisor updated profile", "ok");
    } catch (e) {
      addChat("bot", `Error: ${e.message}`);
    } finally {
      sendBtn.disabled = false;
      input.focus();
    }
  }

  async function resetChat() {
    if (!state.sessionId) return;
    try { await api.resetChat(state.sessionId); } catch (e) { /* ignore */ }
    state.sessionId = newSessionId();
    $("#chatLog").innerHTML = '<p class="muted center">Session reset. Generate advice to continue.</p>';
    toast("Chat session reset", "");
  }

  // ============================================================
  //  Data loading
  // ============================================================
  async function loadMetrics() {
    const btn = $("#refreshBtn");
    btn.disabled = true;
    try {
      const m = await api.metrics(state.days, parseFloat($("#baselineInput").value) || null);
      state.metrics = m;
      renderDashboard(m);
    } catch (e) {
      toast(`Metrics: ${e.message}`, "err");
      $("#heroCard").innerHTML = `<div class="muted">Could not load metrics.<br>${e.message}</div>`;
    } finally {
      btn.disabled = false;
    }
  }

  async function loadProfile() {
    try {
      const p = await api.getProfile();
      state.profile = p;
      renderProfile(p);
    } catch (e) {
      toast(`Profile: ${e.message}`, "err");
    }
  }

  async function checkHealth() {
    const node = $("#apiStatus");
    $("#apiHost").textContent = API;
    try {
      const h = await api.health();
      node.classList.add("ok"); node.classList.remove("err");
      $(".api-status-text", node).textContent = "API online";
    } catch (e) {
      node.classList.add("err"); node.classList.remove("ok");
      $(".api-status-text", node).textContent = "API offline";
    }
  }

  // ============================================================
  //  View routing
  // ============================================================
  function setView(v) {
    state.view = v;
    $$(".nav-item").forEach(n => n.classList.toggle("active", n.dataset.view === v));
    $$(".view").forEach(s => s.classList.add("hidden"));
    $(`#view-${v}`).classList.remove("hidden");
    const titles = { dashboard: "Dashboard", profile: "Profile", advisor: "AI Advisor" };
    $("#viewTitle").textContent = titles[v] || v;
    if (v === "dashboard" && !state.metrics) loadMetrics();
    if (v === "profile" && !state.profile) loadProfile();
  }

  // ============================================================
  //  Wire up
  // ============================================================
  function init() {
    $$(".nav-item").forEach(n => n.addEventListener("click", () => setView(n.dataset.view)));
    $("#refreshBtn").addEventListener("click", loadMetrics);
    $("#saveProfileBtn").addEventListener("click", saveProfile);
    $("#adviseBtn").addEventListener("click", generateAdvice);
    $("#chatForm").addEventListener("submit", sendChat);
    $("#resetChatBtn").addEventListener("click", resetChat);

    checkHealth();
    setInterval(checkHealth, 30000);
    loadMetrics();
    loadProfile();
  }

  document.addEventListener("DOMContentLoaded", init);
})();
