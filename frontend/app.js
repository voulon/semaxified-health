/* ============================================
   Sleep Quality Advisor — Frontend Logic
   ============================================ */

const API_BASE = 'http://127.0.0.1:8080';

// ---- DOM refs ----
const $ = (sel) => document.querySelector(sel);
const $$ = (sel) => document.querySelectorAll(sel);

const dom = {
  healthBadge: $('#healthBadge'),
  healthText: $('.health-text'),
  loading: $('#loadingOverlay'),
  dashboard: $('#dashboard'),
  targetDate: $('#targetDate'),
  scoreValue: $('#scoreValue'),
  scoreTarget: $('#scoreTarget'),
  scoreDelta: $('#scoreDelta'),
  regularityValue: $('#regularityValue'),
  regularityGauge: $('#regularityGauge'),
  debtValue: $('#debtValue'),
  fatigueValue: $('#fatigueValue'),
  activeMinValue: $('#activeMinValue'),
  caloriesValue: $('#caloriesValue'),
  rollingValue: $('#rollingValue'),
  pvtLapses: $('#pvtLapses'),
  lapseIncrease: $('#lapseIncrease'),
  deprivationDays: $('#deprivationDays'),
  sriScore: $('#sriScore'),
  sriQuintile: $('#sriQuintile'),
  mortalityNote: $('#mortalityNote'),
  fatLossEff: $('#fatLossEff'),
  musclePenalty: $('#musclePenalty'),
  bodyNote: $('#bodyNote'),
  testosteroneDrop: $('#testosteroneDrop'),
  agingEquiv: $('#agingEquiv'),
  viralSusceptibility: $('#viralSusceptibility'),
  infectionRisk: $('#infectionRisk'),
  motorAccuracy: $('#motorAccuracy'),
  sprintSpeed: $('#sprintSpeed'),
  adviceContent: $('#adviceContent'),
  adviceUpdates: $('#adviceUpdates'),
  profileModal: $('#profileModal'),
};

// ---- Charts ----
let stagesChart = null;
let scoreRingChart = null;

// ---- Helpers ----
function fmt(val, decimals = 1) {
  if (val == null) return '--';
  return Number(val).toFixed(decimals);
}

function pct(val) {
  if (val == null) return '--';
  return (Number(val) * 100).toFixed(1) + '%';
}

function setHealth(ok) {
  dom.healthBadge.classList.remove('ok', 'err');
  dom.healthBadge.classList.add(ok ? 'ok' : 'err');
  dom.healthText.textContent = ok ? 'API Online' : 'API Offline';
}

function showError(section) {
  if (section === 'metrics') {
    const adviceEl = document.querySelector('.advice-content');
    // Show a gentle warning in the hero area
    const scoreVal = document.getElementById('scoreValue');
    if (scoreVal) scoreVal.textContent = 'N/A';
    const scoreDelta = document.getElementById('scoreDelta');
    if (scoreDelta) {
      scoreDelta.textContent = 'Metrics unavailable — check backend Google Health API credentials';
      scoreDelta.className = 'score-delta neutral';
    }
  }
}

// ---- API ----
async function apiFetch(path, opts = {}) {
  const res = await fetch(`${API_BASE}${path}`, {
    headers: { 'Content-Type': 'application/json' },
    ...opts,
  });
  if (!res.ok) throw new Error(`${res.status} ${res.statusText}`);
  return res.json();
}

async function checkHealth() {
  try {
    await apiFetch('/api/health');
    setHealth(true);
    return true;
  } catch {
    setHealth(false);
    return false;
  }
}

async function fetchMetrics(days = 7) {
  return apiFetch(`/api/metrics?days=${days}`);
}

async function fetchProfile() {
  return apiFetch('/api/profile');
}

async function updateProfile(updates) {
  return apiFetch('/api/profile', {
    method: 'POST',
    body: JSON.stringify({ updates }),
  });
}

async function getAdvice(baseline) {
  const body = baseline ? { baseline_sleep_target: baseline } : {};
  return apiFetch('/api/advise', {
    method: 'POST',
    body: JSON.stringify(body),
  });
}

// ---- Render: Score Ring ----
function renderScoreRing(actual, target) {
  const canvas = $('#scoreRing');
  const ctx = canvas.getContext('2d');
  const dpr = window.devicePixelRatio || 1;
  canvas.width = 200 * dpr;
  canvas.height = 200 * dpr;
  ctx.scale(dpr, dpr);

  const cx = 100, cy = 100, r = 80, lw = 12;
  const ratio = Math.min(actual / target, 1);
  const startAngle = 0.75 * Math.PI;
  const endAngle = 2.25 * Math.PI;
  const sweep = startAngle + (endAngle - startAngle) * ratio;

  // Background arc
  ctx.beginPath();
  ctx.arc(cx, cy, r, startAngle, endAngle);
  ctx.strokeStyle = 'rgba(255,255,255,0.06)';
  ctx.lineWidth = lw;
  ctx.lineCap = 'round';
  ctx.stroke();

  // Gradient fill arc
  if (ratio > 0) {
    const grad = ctx.createLinearGradient(20, 20, 180, 180);
    grad.addColorStop(0, '#a78bfa');
    grad.addColorStop(1, '#38bdf8');
    ctx.beginPath();
    ctx.arc(cx, cy, r, startAngle, sweep);
    ctx.strokeStyle = grad;
    ctx.lineWidth = lw;
    ctx.lineCap = 'round';
    ctx.stroke();

    // Glow
    ctx.beginPath();
    ctx.arc(cx, cy, r, startAngle, sweep);
    ctx.strokeStyle = 'rgba(167, 139, 250, 0.25)';
    ctx.lineWidth = lw + 8;
    ctx.lineCap = 'round';
    ctx.stroke();
  }
}

// ---- Render: Stages Chart ----
function renderStagesChart(stages) {
  const ctx = $('#stagesChart').getContext('2d');

  if (stagesChart) stagesChart.destroy();

  const labels = ['Deep Sleep', 'REM Sleep', 'Awake'];
  const actual = [
    stages.deep_sleep_ratio * 100,
    stages.rem_sleep_ratio * 100,
    stages.awake_ratio * 100,
  ];
  const target = [
    stages.deep_sleep_ratio_target * 100,
    stages.rem_sleep_ratio_target * 100,
    stages.awake_ratio_target * 100,
  ];

  stagesChart = new Chart(ctx, {
    type: 'bar',
    data: {
      labels,
      datasets: [
        {
          label: 'Actual',
          data: actual,
          backgroundColor: [
            'rgba(167, 139, 250, 0.7)',
            'rgba(56, 189, 248, 0.7)',
            'rgba(251, 113, 133, 0.7)',
          ],
          borderColor: [
            '#a78bfa',
            '#38bdf8',
            '#fb7185',
          ],
          borderWidth: 2,
          borderRadius: 8,
          borderSkipped: false,
        },
        {
          label: 'Target',
          data: target,
          backgroundColor: [
            'rgba(167, 139, 250, 0.15)',
            'rgba(56, 189, 248, 0.15)',
            'rgba(251, 113, 133, 0.15)',
          ],
          borderColor: [
            'rgba(167, 139, 250, 0.4)',
            'rgba(56, 189, 248, 0.4)',
            'rgba(251, 113, 133, 0.4)',
          ],
          borderWidth: 2,
          borderRadius: 8,
          borderSkipped: false,
          borderDash: [4, 4],
        },
      ],
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      plugins: {
        legend: {
          position: 'top',
          labels: {
            color: '#9898b0',
            font: { family: "'Inter', sans-serif", size: 11 },
            boxWidth: 12,
            boxHeight: 12,
            borderRadius: 3,
            useBorderRadius: true,
          },
        },
        tooltip: {
          backgroundColor: 'rgba(13, 13, 26, 0.95)',
          titleColor: '#eeeef5',
          bodyColor: '#9898b0',
          borderColor: 'rgba(167, 139, 250, 0.2)',
          borderWidth: 1,
          cornerRadius: 10,
          padding: 12,
          callbacks: {
            label: (ctx) => `${ctx.dataset.label}: ${ctx.parsed.y.toFixed(1)}%`,
          },
        },
      },
      scales: {
        x: {
          ticks: { color: '#5e5e7a', font: { family: "'Inter', sans-serif", size: 11 } },
          grid: { display: false },
          border: { display: false },
        },
        y: {
          ticks: {
            color: '#5e5e7a',
            font: { family: "'Inter', sans-serif", size: 11 },
            callback: (v) => v + '%',
          },
          grid: { color: 'rgba(255,255,255,0.03)' },
          border: { display: false },
        },
      },
    },
  });
}

// ---- Render: Regularity Gauge ----
function renderGauge(value) {
  const fill = dom.regularityGauge.querySelector('.gauge-fill');
  // value 0-100 maps to 0-270deg rotation offset from the base 225deg
  const ratio = Math.min(value / 100, 1);
  const deg = 225 + ratio * 270;
  fill.style.transform = `rotate(${deg}deg)`;
  dom.regularityValue.textContent = fmt(value, 1);
}

// ---- Render: All Metrics ----
function renderMetrics(data) {
  const m = data.target_date_metrics;
  const s = data.sleep_stages;
  const d = data.deterministic_indicators;
  const r = data.calculated_research_statistics;

  // Date
  dom.targetDate.textContent = m.date;

  // Score ring
  dom.scoreValue.textContent = fmt(m.actual_asleep_hours);
  dom.scoreTarget.textContent = fmt(m.dynamic_target_hours);
  renderScoreRing(m.actual_asleep_hours, m.dynamic_target_hours);

  // Delta
  const delta = m.duration_delta_hours;
  dom.scoreDelta.textContent = `${delta >= 0 ? '+' : ''}${fmt(delta)} hrs vs target`;
  dom.scoreDelta.className = 'score-delta ' + (delta < -0.5 ? 'negative' : delta > 0.5 ? 'positive' : 'neutral');

  // Regularity
  renderGauge(m.sleep_regularity_index_proxy);

  // Stages
  renderStagesChart(s);

  // Deterministic
  dom.debtValue.textContent = fmt(d.accumulated_sleep_debt_hours);
  dom.fatigueValue.textContent = fmt(d.activity_fatigue_extension_hours);
  dom.activeMinValue.textContent = fmt(d.prior_day_active_minutes, 0);
  dom.caloriesValue.textContent = fmt(d.prior_day_calories_burned, 0);
  dom.rollingValue.textContent = fmt(d.rolling_average_sleep_hours);

  // Research: Cognitive
  if (r.van_dongen_2003_cognitive) {
    const c = r.van_dongen_2003_cognitive;
    dom.pvtLapses.textContent = fmt(c.predicted_pvt_lapses);
    dom.lapseIncrease.textContent = '+' + fmt(c.increase_in_lapses);
    dom.deprivationDays.textContent = fmt(c.tsd_equivalent_deprivation_days);
  }

  // Research: Mortality
  if (r.windred_2024_mortality) {
    const w = r.windred_2024_mortality;
    dom.sriScore.textContent = fmt(w.sri_score);
    dom.sriQuintile.textContent = w.sri_quintile || '--';
    dom.mortalityNote.textContent = w.all_cause_mortality_reduction || '';
  }

  // Research: Body
  if (r.nedeltcheva_2010_body_composition) {
    const b = r.nedeltcheva_2010_body_composition;
    dom.fatLossEff.textContent = fmt(b.fat_loss_efficiency_percent) + '%';
    dom.musclePenalty.textContent = fmt(b.muscle_loss_penalty_multiplier) + '×';
    dom.bodyNote.textContent = b.optimal_benefit_statement || '';
  }

  // Research: Endocrine
  if (r.leproult_2011_endocrine) {
    const e = r.leproult_2011_endocrine;
    dom.testosteroneDrop.textContent = e.testosterone_drop_prediction || '--';
    dom.agingEquiv.textContent = e.aging_equivalence || '--';
  }

  // Research: Immune
  if (r.prather_2015_immune) {
    const im = r.prather_2015_immune;
    dom.viralSusceptibility.textContent = fmt(im.viral_susceptibility_multiplier) + '×';
    dom.infectionRisk.textContent = fmt(im.infection_risk_increase_percent) + '%';
  }

  // Research: Athletic
  if (r.mah_2011_athletic) {
    const a = r.mah_2011_athletic;
    dom.motorAccuracy.textContent = '+' + fmt(a.predicted_fine_motor_accuracy_boost_percent) + '%';
    dom.sprintSpeed.textContent = '+' + fmt(a.predicted_sprint_speed_boost_percent) + '%';
  }
}

// ---- Render: Profile ----
function renderProfile(profile) {
  const c = profile.user_constraints || {};
  $('#inputWeekdayWake').value = c.weekday_wakeup_time || '';
  $('#inputWeekendWake').value = c.weekend_wakeup_time || '';
  $('#inputEarliestBed').value = c.earliest_bedtime || '';
  $('#inputLatestBed').value = c.latest_bedtime || '';

  const g = profile.active_habit_goals || {};
  $('#inputTargetRegularity').value = g.target_sleep_regularity_index ?? '';
  $('#inputStrategy').value = g.sleep_extension_strategy || 'gradual';
  $('#inputWeekendCatchup').checked = !!g.weekend_catchup_allowed;

  const prefs = profile.user_preferences || [];
  const list = $('#preferencesList');
  list.innerHTML = '';
  if (prefs.length === 0) {
    list.innerHTML = '<div class="pref-item empty">No preferences recorded.</div>';
  } else {
    prefs.forEach((p) => {
      const div = document.createElement('div');
      div.className = 'pref-item';
      div.textContent = p;
      list.appendChild(div);
    });
  }
}

// ---- Advice ----
function renderAdvice(result) {
  dom.adviceContent.innerHTML = '';
  const p = document.createElement('p');
  p.className = 'advice-text';
  p.textContent = result.advice || 'No advice generated.';
  dom.adviceContent.appendChild(p);

  dom.adviceUpdates.style.display = result.updates_applied ? 'block' : 'none';
}

// ---- Profile Modal ----
function openProfileModal(profile) {
  renderProfile(profile);
  dom.profileModal.classList.add('open');
}

function closeProfileModal() {
  dom.profileModal.classList.remove('open');
}

async function saveProfile() {
  const updates = {};

  const constraints = {};
  const w = $('#inputWeekdayWake').value;
  const we = $('#inputWeekendWake').value;
  const eb = $('#inputEarliestBed').value;
  const lb = $('#inputLatestBed').value;
  if (w) constraints.weekday_wakeup_time = w;
  if (we) constraints.weekend_wakeup_time = we;
  if (eb) constraints.earliest_bedtime = eb;
  if (lb) constraints.latest_bedtime = lb;
  if (Object.keys(constraints).length) updates.user_constraints = constraints;

  const goals = {};
  const tr = $('#inputTargetRegularity').value;
  if (tr) goals.target_sleep_regularity_index = Number(tr);
  goals.sleep_extension_strategy = $('#inputStrategy').value;
  goals.weekend_catchup_allowed = $('#inputWeekendCatchup').checked;
  updates.active_habit_goals = goals;

  try {
    await updateProfile(updates);
    closeProfileModal();
    await loadDashboard();
  } catch (e) {
    console.error('Failed to save profile:', e);
    alert('Failed to save profile: ' + e.message);
  }
}

// ---- Main Load ----
let currentProfile = null;

async function loadDashboard() {
  dom.loading.classList.remove('hidden');

  try {
    const [healthRes, metricsRes, profileRes] = await Promise.allSettled([
      checkHealth(),
      fetchMetrics(),
      fetchProfile(),
    ]);

    // Health
    const healthOk = healthRes.status === 'fulfilled' ? healthRes.value : false;
    setHealth(healthOk);

    // Metrics — may fail if Google Health API is unavailable
    if (metricsRes.status === 'fulfilled') {
      renderMetrics(metricsRes.value);
    } else {
      console.warn('Metrics unavailable:', metricsRes.reason);
      showError('metrics');
    }

    // Profile
    if (profileRes.status === 'fulfilled') {
      currentProfile = profileRes.value;
      renderProfile(profileRes.value);
    }
  } catch (e) {
    console.error('Dashboard load failed:', e);
    setHealth(false);
  } finally {
    dom.loading.classList.add('hidden');
  }
}

// ---- Init ----
document.addEventListener('DOMContentLoaded', () => {
  loadDashboard();

  // Refresh
  $('#btnRefresh').addEventListener('click', loadDashboard);

  // Profile modal
  $('#btnProfile').addEventListener('click', () => {
    if (currentProfile) openProfileModal(currentProfile);
    else fetchProfile().then(openProfileModal).catch(console.error);
  });
  $('#btnCloseProfile').addEventListener('click', closeProfileModal);
  $('#btnCancelProfile').addEventListener('click', closeProfileModal);
  $('#btnSaveProfile').addEventListener('click', saveProfile);

  // Close modal on overlay click
  dom.profileModal.addEventListener('click', (e) => {
    if (e.target === dom.profileModal) closeProfileModal();
  });

  // Escape key
  document.addEventListener('keydown', (e) => {
    if (e.key === 'Escape') closeProfileModal();
  });

  // Advice
  $('#btnAdvise').addEventListener('click', async () => {
    const btn = $('#btnAdvise');
    btn.disabled = true;
    btn.textContent = 'Thinking...';
    dom.adviceContent.innerHTML = '<div class="loading-overlay"><div class="spinner"></div><p>Consulting the research literature...</p></div>';

    try {
      const result = await getAdvice();
      renderAdvice(result);
      // Refresh profile in case advisor updated it
      if (result.updates_applied) {
        currentProfile = result.current_profile || await fetchProfile();
      }
    } catch (e) {
      console.error('Advice failed:', e);
      dom.adviceContent.innerHTML = '<p class="advice-placeholder" style="color: var(--accent-rose);">Failed to get advice: ' + e.message + '</p>';
    } finally {
      btn.disabled = false;
      btn.innerHTML = '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5" stroke-linecap="round"><path d="M12 2L2 7l10 5 10-5-10-5z"/><path d="M2 17l10 5 10-5"/><path d="M2 12l10 5 10-5"/></svg> Get Personalized Advice';
    }
  });
});
