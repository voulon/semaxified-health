// API Configuration
const API_BASE = 'http://127.0.0.1:8080/api';

// State Management
let state = {
  demoMode: true,
  activeTab: 'dashboard',
  metrics: null,
  profile: null,
  chatSessionId: 'session_' + Math.random().toString(36).substring(2, 11),
  chatHistory: [],
  charts: {
    stages: null,
    history: null
  }
};

// Mock Data matching the backend response schema
const MOCK_DATA = {
  target_date_metrics: {
    date: new Date().toISOString().split('T')[0],
    actual_asleep_hours: 6.67,
    dynamic_target_hours: 8.50,
    duration_delta_hours: -1.83,
    session_in_bed_hours: 7.20,
    awake_hours: 0.53,
    sleep_regularity_index_proxy: 76.6
  },
  sleep_stages: {
    deep_sleep_ratio: 0.12,
    deep_sleep_ratio_target: 0.15,
    deep_sleep_delta: -0.03,
    rem_sleep_ratio: 0.19,
    rem_sleep_ratio_target: 0.20,
    rem_sleep_delta: -0.01,
    awake_ratio: 0.073, // Derived from awake_hours / session_in_bed_hours
    awake_ratio_target: 0.10,
    awake_ratio_delta: -0.027
  },
  deterministic_indicators: {
    accumulated_sleep_debt_hours: 3.20,
    activity_fatigue_extension_hours: 1.00,
    prior_day_active_minutes: 185.0,
    prior_day_calories_burned: 950.0,
    rolling_average_sleep_hours: 6.95
  },
  calculated_research_statistics: {
    van_dongen_2003_cognitive: {
      predicted_pvt_lapses: 5.4,
      increase_in_lapses: 2.2,
      tsd_equivalent_deprivation_days: 0.45
    },
    windred_2024_mortality: {
      sri_score: 76.6,
      sri_quintile: "Q3",
      all_cause_mortality_reduction: "12% lower all-cause mortality risk",
      cardiometabolic_mortality_reduction: "15% lower cardiometabolic mortality risk",
      optimal_sri_comparison_benefit: "20% - 35% reduction in mortality hazard"
    },
    nedeltcheva_2010_body_composition: {
      fat_loss_efficiency_percent: 78.4,
      muscle_loss_penalty_multiplier: 1.25,
      optimal_benefit_statement: "Sleeping 8.5 hours would restore fat loss efficiency by +22% and reduce lean mass wasting rate by 20%."
    },
    leproult_2011_endocrine: {
      testosterone_drop_prediction: "10% - 15% reduction in daytime testosterone",
      aging_equivalence: "10 years of endocrine aging"
    },
    prather_2015_immune: {
      viral_susceptibility_multiplier: 4.2,
      infection_risk_increase_percent: 320.0
    },
    mah_2011_athletic: {
      predicted_fine_motor_accuracy_boost_percent: 9.0,
      predicted_sprint_speed_boost_percent: 5.0
    }
  }
};

const MOCK_PROFILE = {
  user_constraints: {
    weekday_wakeup_time: "07:30",
    weekend_wakeup_time: "09:00",
    earliest_bedtime: "22:15",
    latest_bedtime: "01:00"
  },
  active_habit_goals: {
    target_sleep_regularity_index: 80.0,
    sleep_extension_strategy: "gradual",
    weekend_catchup_allowed: true
  },
  user_preferences: [
    "Prefers not to have sleep recommendations exceeding 8.5 hours unless extreme activity fatigue is recorded.",
    "Has family commitments on Friday evenings making bedtime before 23:30 difficult."
  ],
  active_decisions: []
};

const MOCK_ADVICE = "Your sleep regularity index (SRI) is currently at 76.6 (Q3 quintile). This carries a slightly elevated all-cause mortality hazard compared to optimal sleepers. Last night, you achieved 6.67 hours of sleep against a dynamic target of 8.50 hours. This deficit is driven by an accumulated sleep debt of 3.20 hours and elevated fatigue (+1.0h) from yesterday's 185 active minutes. Research indicates your fat loss efficiency has dropped to 78.4%, and your immune system susceptibility is elevated 4.2x (Prather 2015). Action plan: Align with your weekend target of 9:00 AM wakeup, but prioritize getting to bed tonight by 22:30. Avoid late caffeine, and execute a gradual sleep extension strategy to repay your sleep debt.";

// Helper function to generate mock historical trend
function generateMockHistory(days = 7, targetDateMetrics = null) {
  const dates = [];
  const actuals = [];
  const targets = [];
  const baseDate = new Date();
  
  for (let i = days - 1; i >= 0; i--) {
    const d = new Date(baseDate);
    d.setDate(baseDate.getDate() - i);
    dates.push(d.toLocaleDateString(undefined, { month: 'short', day: 'numeric' }));
    
    // Most recent day matches targetDateMetrics
    if (i === 0 && targetDateMetrics) {
      actuals.push(targetDateMetrics.actual_asleep_hours);
      targets.push(targetDateMetrics.dynamic_target_hours);
    } else {
      // Generate realistic fluctuations
      const randSleep = 6.0 + Math.random() * 2.2;
      const randTarget = 7.5 + Math.random() * 1.5;
      actuals.push(parseFloat(randSleep.toFixed(2)));
      targets.push(parseFloat(randTarget.toFixed(2)));
    }
  }
  
  return { dates, actuals, targets };
}

// Show global loading screen
function showLoading(text = "Analyzing Sleep Data...") {
  const loader = document.getElementById('global-loading');
  const loaderText = document.getElementById('loading-text');
  loaderText.textContent = text;
  loader.classList.remove('opacity-0', 'pointer-events-none');
}

// Hide global loading screen
function hideLoading() {
  const loader = document.getElementById('global-loading');
  loader.classList.add('opacity-0', 'pointer-events-none');
}

// Show a non-blocking toast message
function showToast(message, type = 'success') {
  const toast = document.createElement('div');
  toast.className = `fixed bottom-5 right-5 z-50 px-5 py-3 rounded-xl shadow-2xl border text-sm font-medium transition-all duration-300 transform translate-y-10 opacity-0`;
  
  if (type === 'success') {
    toast.className += ' bg-emerald-950/90 text-emerald-300 border-emerald-500/30';
  } else if (type === 'error') {
    toast.className += ' bg-rose-950/90 text-rose-300 border-rose-500/30';
  } else {
    toast.className += ' bg-slate-900/90 text-indigo-300 border-indigo-500/30';
  }
  
  toast.textContent = message;
  document.body.appendChild(toast);
  
  // Animate in
  setTimeout(() => {
    toast.classList.remove('translate-y-10', 'opacity-0');
  }, 100);
  
  // Remove after 3s
  setTimeout(() => {
    toast.classList.add('translate-y-10', 'opacity-0');
    setTimeout(() => toast.remove(), 300);
  }, 3000);
}

// Check Backend Health & Enable / Disable Demo Mode UI
async function checkBackendHealth() {
  try {
    const res = await fetch(`${API_BASE}/health`);
    if (res.ok) {
      const dot = document.getElementById('api-status-dot');
      const txt = document.getElementById('api-status-text');
      dot.className = 'w-2.5 h-2.5 rounded-full bg-emerald-500 shadow-[0_0_8px_#10B981]';
      txt.textContent = 'Backend: Active';
      return true;
    }
  } catch (e) {
    // Backend offline
  }
  
  const dot = document.getElementById('api-status-dot');
  const txt = document.getElementById('api-status-text');
  dot.className = 'w-2.5 h-2.5 rounded-full bg-rose-500 shadow-[0_0_8px_#F43F5E] animate-pulse';
  txt.textContent = 'Backend: Offline (Demo Active)';
  return false;
}

// Fetch Profile from server or return mock
async function fetchProfile() {
  if (state.demoMode) {
    state.profile = JSON.parse(JSON.stringify(MOCK_PROFILE));
    return state.profile;
  }
  
  try {
    const res = await fetch(`${API_BASE}/profile`);
    if (res.ok) {
      state.profile = await res.json();
      return state.profile;
    }
  } catch (e) {
    console.error('Failed to fetch profile from backend, using mock', e);
  }
  
  state.profile = JSON.parse(JSON.stringify(MOCK_PROFILE));
  return state.profile;
}

// Fetch metrics from server or return mock
async function fetchMetrics(days = 7) {
  if (state.demoMode) {
    state.metrics = JSON.parse(JSON.stringify(MOCK_DATA));
    return state.metrics;
  }
  
  try {
    const res = await fetch(`${API_BASE}/metrics?days=${days}`);
    if (res.ok) {
      state.metrics = await res.json();
      return state.metrics;
    } else {
      // Backend returned 500 or similar (likely missing credentials)
      showToast('Backend lacks Google Health credentials. Activating Demo Mode.', 'info');
      toggleDemoMode(true);
      state.metrics = JSON.parse(JSON.stringify(MOCK_DATA));
      return state.metrics;
    }
  } catch (e) {
    console.error('Failed to fetch metrics from backend, using mock', e);
    toggleDemoMode(true);
    state.metrics = JSON.parse(JSON.stringify(MOCK_DATA));
    return state.metrics;
  }
}

// Tab Switching
function initTabs() {
  const tabs = document.querySelectorAll('[data-tab]');
  tabs.forEach(tab => {
    tab.addEventListener('click', () => {
      const targetTab = tab.getAttribute('data-tab');
      
      // Update Tab Buttons UI
      tabs.forEach(t => {
        if (t.getAttribute('data-tab') === targetTab) {
          t.className = 'w-full flex items-center space-x-3 px-4 py-3 rounded-xl text-sm font-medium transition-all duration-200 bg-indigo-500/10 text-indigo-400 border border-indigo-500/20 active-tab-btn';
        } else {
          t.className = 'w-full flex items-center space-x-3 px-4 py-3 rounded-xl text-sm font-medium transition-all duration-200 text-slate-400 hover:text-slate-200 hover:bg-[#161C2C]/50';
        }
      });
      
      // Hide all panels
      document.querySelectorAll('.tab-pane').forEach(panel => {
        panel.classList.add('hidden');
      });
      
      // Show active panel
      const targetPanel = document.getElementById(`tab-${targetTab}`);
      if (targetPanel) {
        targetPanel.classList.remove('hidden');
      }
      
      state.activeTab = targetTab;
      
      // Re-trigger layout for ApexCharts as size changes on display block
      setTimeout(() => {
        if (state.charts.stages) state.charts.stages.windowResizeHandler();
        if (state.charts.history) state.charts.history.windowResizeHandler();
      }, 50);
      
      // Clear notification badge
      if (targetTab === 'chat') {
        document.getElementById('chat-badge').classList.add('hidden');
      }
    });
  });
}

// Draw/Update Charts
function updateCharts(days = 7) {
  // 1. SLEEP STAGES DONUT CHART
  const s = state.metrics.sleep_stages;
  
  // Calculate Light Sleep Ratio (remainder)
  const actualLight = Math.max(0, 1 - s.deep_sleep_ratio - s.rem_sleep_ratio - s.awake_ratio);
  const targetLight = Math.max(0, 1 - s.deep_sleep_ratio_target - s.rem_sleep_ratio_target - s.awake_ratio_target);
  
  const seriesValues = [
    parseFloat((s.deep_sleep_ratio * 100).toFixed(1)),
    parseFloat((s.rem_sleep_ratio * 100).toFixed(1)),
    parseFloat((actualLight * 100).toFixed(1)),
    parseFloat((s.awake_ratio * 100).toFixed(1))
  ];
  
  const stageLabels = ['Deep Sleep', 'REM Sleep', 'Light Sleep', 'Awake/Restless'];
  const stageColors = ['#6366F1', '#A855F7', '#3B82F6', '#F59E0B'];
  
  if (!state.charts.stages) {
    const options = {
      series: seriesValues,
      chart: {
        type: 'donut',
        height: 250,
        foreColor: '#94a3b8',
        background: 'transparent'
      },
      labels: stageLabels,
      colors: stageColors,
      stroke: {
        show: true,
        width: 2,
        colors: ['#0f172a']
      },
      plotOptions: {
        pie: {
          donut: {
            size: '72%',
            background: 'transparent',
            labels: {
              show: true,
              name: {
                show: true,
                fontSize: '13px',
                fontFamily: 'Outfit',
                fontWeight: 600,
                color: '#64748b',
                offsetY: -5
              },
              value: {
                show: true,
                fontSize: '22px',
                fontFamily: 'Outfit',
                fontWeight: 800,
                color: '#e2e8f0',
                offsetY: 5,
                formatter: function (val) {
                  return val + '%';
                }
              },
              total: {
                show: true,
                showAlways: true,
                label: 'Efficiency',
                fontSize: '11px',
                fontFamily: 'Outfit',
                fontWeight: 500,
                color: '#64748b',
                formatter: function (w) {
                  // efficiency proxy = 100 - awake%
                  const awakeIndex = 3;
                  const efficiency = 100 - w.globals.series[awakeIndex];
                  return efficiency.toFixed(1) + '%';
                }
              }
            }
          }
        }
      },
      legend: {
        show: false
      },
      dataLabels: {
        enabled: false
      },
      tooltip: {
        theme: 'dark',
        style: {
          fontFamily: 'Outfit',
          fontSize: '12px'
        }
      }
    };
    
    state.charts.stages = new ApexCharts(document.querySelector('#sleep-stages-chart'), options);
    state.charts.stages.render();
  } else {
    state.charts.stages.updateSeries(seriesValues);
  }
  
  // Render Sleep Stage Custom Legend with targets
  const legendContainer = document.getElementById('sleep-stages-legend');
  legendContainer.innerHTML = '';
  
  const stageTargets = [
    s.deep_sleep_ratio_target * 100,
    s.rem_sleep_ratio_target * 100,
    targetLight * 100,
    s.awake_ratio_target * 100
  ];
  
  const stageDeltas = [
    s.deep_sleep_delta * 100,
    s.rem_sleep_delta * 100,
    (actualLight - targetLight) * 100,
    s.awake_ratio_delta * 100
  ];
  
  stageLabels.forEach((label, idx) => {
    const act = seriesValues[idx];
    const tgt = stageTargets[idx];
    const dlt = stageDeltas[idx];
    const isWorse = label === 'Awake/Restless' ? dlt > 0 : dlt < 0;
    const deltaClass = dlt === 0 ? 'text-slate-400' : (isWorse ? 'text-rose-400' : 'text-emerald-400');
    const deltaSign = dlt > 0 ? '+' : '';
    
    const legendItem = document.createElement('div');
    legendItem.className = 'flex items-center justify-between text-xs py-1 hover:bg-slate-800/30 px-2 rounded-lg transition-colors';
    legendItem.innerHTML = `
      <div class="flex items-center space-x-2">
        <span class="w-2.5 h-2.5 rounded-full" style="background-color: ${stageColors[idx]}"></span>
        <span class="font-medium text-slate-300">${label}</span>
      </div>
      <div class="flex items-center space-x-3">
        <span class="text-slate-400">${act.toFixed(1)}% <span class="text-[10px] text-slate-500">vs ${tgt.toFixed(0)}%</span></span>
        <span class="font-bold ${deltaClass}">${deltaSign}${dlt.toFixed(1)}%</span>
      </div>
    `;
    legendContainer.appendChild(legendItem);
  });
  
  // 2. SLEEP HISTORY & DYNAMIC TARGET TREND CHART
  const trendData = generateMockHistory(days, state.metrics.target_date_metrics);
  
  if (!state.charts.history) {
    const options = {
      series: [
        {
          name: 'Actual Sleep Duration',
          type: 'area',
          data: trendData.actuals
        },
        {
          name: 'Dynamic Sleep Target',
          type: 'line',
          data: trendData.targets
        }
      ],
      chart: {
        height: 300,
        type: 'line',
        toolbar: {
          show: false
        },
        foreColor: '#94a3b8',
        background: 'transparent'
      },
      stroke: {
        width: [3, 3],
        curve: 'smooth',
        dashArray: [0, 6]
      },
      colors: ['#6366F1', '#10B981'],
      fill: {
        type: ['gradient', 'solid'],
        gradient: {
          shade: 'dark',
          type: "vertical",
          shadeIntensity: 0.5,
          gradientToColors: undefined,
          inverseColors: true,
          opacityFrom: 0.35,
          opacityTo: 0.05,
          stops: [0, 90, 100]
        }
      },
      markers: {
        size: [4, 0],
        colors: ['#6366F1'],
        strokeColors: '#080B11',
        strokeWidth: 2,
        hover: {
          size: 6
        }
      },
      xaxis: {
        categories: trendData.dates,
        axisBorder: {
          show: false
        },
        axisTicks: {
          show: false
        }
      },
      yaxis: {
        min: 4,
        max: 11,
        tickAmount: 7,
        labels: {
          formatter: function (val) {
            return val.toFixed(1) + 'h';
          }
        }
      },
      grid: {
        borderColor: 'rgba(255,255,255,0.05)',
        strokeDashArray: 4,
        padding: {
          left: 10,
          right: 10
        }
      },
      legend: {
        position: 'top',
        horizontalAlign: 'right',
        offsetY: -10,
        fontFamily: 'Outfit',
        fontWeight: 500,
        markers: {
          radius: 12
        }
      },
      tooltip: {
        theme: 'dark',
        shared: true,
        intersect: false,
        style: {
          fontFamily: 'Outfit',
          fontSize: '12px'
        },
        y: {
          formatter: function (val) {
            return val.toFixed(2) + ' hours';
          }
        }
      }
    };
    
    state.charts.history = new ApexCharts(document.querySelector('#sleep-history-chart'), options);
    state.charts.history.render();
  } else {
    state.charts.history.updateOptions({
      xaxis: {
        categories: trendData.dates
      }
    });
    state.charts.history.updateSeries([
      {
        name: 'Actual Sleep Duration',
        data: trendData.actuals
      },
      {
        name: 'Dynamic Sleep Target',
        data: trendData.targets
      }
    ]);
  }
}

// Render Dashboard Data in UI
function renderDashboard() {
  const m = state.metrics.target_date_metrics;
  const ind = state.metrics.deterministic_indicators;
  
  // Sri Score Card
  const sri = m.sleep_regularity_index_proxy;
  document.getElementById('stat-sri-value').textContent = sri.toFixed(1);
  const sriCard = document.getElementById('stat-sri-value').closest('.bg-glass');
  
  if (sri >= 80) {
    sriCard.className = sriCard.className.replace(/hover:border-[a-z\-0-9\/]+/g, 'hover:border-emerald-500/40');
    document.getElementById('stat-sri-value').className = 'text-3xl font-extrabold tracking-tight text-emerald-400';
  } else if (sri >= 70) {
    sriCard.className = sriCard.className.replace(/hover:border-[a-z\-0-9\/]+/g, 'hover:border-amber-500/40');
    document.getElementById('stat-sri-value').className = 'text-3xl font-extrabold tracking-tight text-amber-400';
  } else {
    sriCard.className = sriCard.className.replace(/hover:border-[a-z\-0-9\/]+/g, 'hover:border-rose-500/40');
    document.getElementById('stat-sri-value').className = 'text-3xl font-extrabold tracking-tight text-rose-400';
  }
  
  // Asleep Card
  document.getElementById('stat-asleep-value').textContent = m.actual_asleep_hours.toFixed(2) + 'h';
  document.getElementById('stat-asleep-target').innerHTML = `
    <i data-lucide="${m.duration_delta_hours >= 0 ? 'check-circle' : 'trending-up'}" class="w-3.5 h-3.5 mr-1 ${m.duration_delta_hours >= 0 ? 'text-emerald-400' : 'text-indigo-400'}"></i>
    Target: ${m.dynamic_target_hours.toFixed(2)}h (${m.duration_delta_hours >= 0 ? '+' : ''}${m.duration_delta_hours.toFixed(2)}h)
  `;
  
  // Debt Card
  const debt = ind.accumulated_sleep_debt_hours;
  document.getElementById('stat-debt-value').textContent = debt.toFixed(2) + 'h';
  if (debt < 1.0) {
    document.getElementById('stat-debt-value').className = 'text-3xl font-extrabold tracking-tight text-emerald-400';
  } else if (debt < 4.0) {
    document.getElementById('stat-debt-value').className = 'text-3xl font-extrabold tracking-tight text-amber-400';
  } else {
    document.getElementById('stat-debt-value').className = 'text-3xl font-extrabold tracking-tight text-rose-400';
  }
  
  // Fatigue Card
  document.getElementById('stat-fatigue-value').textContent = '+' + ind.activity_fatigue_extension_hours.toFixed(2) + 'h';
  document.getElementById('stat-fatigue-desc').innerHTML = `
    <i data-lucide="flame" class="w-3.5 h-3.5 mr-1 text-amber-500 ${ind.prior_day_active_minutes > 150 ? 'animate-pulse' : ''}"></i>
    From ${ind.prior_day_active_minutes.toFixed(0)}m active yesterday
  `;
  
  // Deterministic Indicators Row
  document.getElementById('ind-calories').textContent = ind.prior_day_calories_burned.toLocaleString(undefined, { maximumFractionDigits: 0 });
  document.getElementById('ind-bed-awake').textContent = `${m.session_in_bed_hours.toFixed(2)}h / ${m.awake_hours.toFixed(2)}h`;
  document.getElementById('ind-rolling-avg').textContent = ind.rolling_average_sleep_hours.toFixed(2) + 'h';
  
  // Rerender Lucide icons for dynamically added HTML elements
  lucide.createIcons();
}

// Render Research Dossier Cards
function renderResearch() {
  const r = state.metrics.calculated_research_statistics;
  
  // Windred 2024
  document.getElementById('wind-sri').textContent = r.windred_2024_mortality.sri_score.toFixed(1);
  document.getElementById('wind-quintile').textContent = r.windred_2024_mortality.sri_quintile;
  document.getElementById('wind-all-cause').textContent = r.windred_2024_mortality.all_cause_mortality_reduction;
  document.getElementById('wind-cardio').textContent = r.windred_2024_mortality.cardiometabolic_mortality_reduction;
  document.getElementById('wind-benefit').textContent = r.windred_2024_mortality.optimal_sri_comparison_benefit;
  
  // Nedeltcheva 2010
  const eff = r.nedeltcheva_2010_body_composition.fat_loss_efficiency_percent;
  document.getElementById('ned-efficiency-val').textContent = eff.toFixed(1) + '%';
  document.getElementById('ned-muscle-penalty').textContent = r.nedeltcheva_2010_body_composition.muscle_loss_penalty_multiplier.toFixed(2) + 'x rate';
  document.getElementById('ned-benefit').textContent = r.nedeltcheva_2010_body_composition.optimal_benefit_statement;
  
  // Update metabolic progress SVG ring
  const circle = document.getElementById('ned-efficiency-ring');
  if (circle) {
    const radius = 34;
    const circumference = 2 * Math.PI * radius; // ~213.6
    const offset = circumference - (eff / 100) * circumference;
    circle.style.strokeDasharray = `${circumference} ${circumference}`;
    circle.style.strokeDashoffset = offset;
  }
  
  // Van Dongen 2003
  document.getElementById('vd-lapses').textContent = r.van_dongen_2003_cognitive.predicted_pvt_lapses.toFixed(1);
  document.getElementById('vd-increase').textContent = '+' + r.van_dongen_2003_cognitive.increase_in_lapses.toFixed(1);
  document.getElementById('vd-deprivation').textContent = r.van_dongen_2003_cognitive.tsd_equivalent_deprivation_days.toFixed(2);
  
  // Leproult 2011
  document.getElementById('lep-drop').textContent = r.leproult_2011_endocrine.testosterone_drop_prediction;
  document.getElementById('lep-aging').textContent = r.leproult_2011_endocrine.aging_equivalence;
  
  // Prather 2015
  document.getElementById('pr-multiplier').textContent = r.prather_2015_immune.viral_susceptibility_multiplier.toFixed(1) + 'x';
  document.getElementById('pr-risk-increase').textContent = '+' + r.prather_2015_immune.infection_risk_increase_percent.toFixed(0) + '%';
  
  // Mah 2011
  document.getElementById('mah-accuracy').textContent = '+' + r.mah_2011_athletic.predicted_fine_motor_accuracy_boost_percent.toFixed(1) + '%';
  document.getElementById('mah-sprint').textContent = '+' + r.mah_2011_athletic.predicted_sprint_speed_boost_percent.toFixed(1) + '%';
}

// Render Profile & Form Fields
function renderProfile() {
  const p = state.profile;
  
  // Set constraints form
  document.getElementById('prof-weekday-wakeup').value = p.user_constraints.weekday_wakeup_time;
  document.getElementById('prof-weekend-wakeup').value = p.user_constraints.weekend_wakeup_time;
  document.getElementById('prof-earliest-bedtime').value = p.user_constraints.earliest_bedtime;
  document.getElementById('prof-latest-bedtime').value = p.user_constraints.latest_bedtime;
  
  // Set targets
  const sriVal = p.active_habit_goals.target_sleep_regularity_index;
  document.getElementById('prof-target-sri').value = sriVal;
  document.getElementById('sri-slider-val').textContent = sriVal;
  
  // Extension & Catchup selectors
  document.getElementById('prof-extension-strategy').value = p.active_habit_goals.sleep_extension_strategy;
  document.getElementById('prof-weekend-catchup').value = String(p.active_habit_goals.weekend_catchup_allowed);
  
  // Navbar Quick Status
  document.getElementById('nav-wakeup-time').textContent = `${p.user_constraints.weekday_wakeup_time} / ${p.user_constraints.weekend_wakeup_time}`;
  
  // Build Lifestyle Preferences List
  const prefContainer = document.getElementById('preferences-list-container');
  prefContainer.innerHTML = '';
  
  if (p.user_preferences.length === 0) {
    prefContainer.innerHTML = `<p class="text-xs text-slate-500 italic py-2">No custom preferences configured.</p>`;
  } else {
    p.user_preferences.forEach((pref, idx) => {
      const row = document.createElement('div');
      row.className = 'flex items-center justify-between bg-[#121724]/40 p-3 rounded-xl border border-glassBorder text-xs hover:border-slate-700 transition-colors group';
      row.innerHTML = `
        <div class="flex items-center space-x-2.5">
          <span class="w-1.5 h-1.5 rounded-full bg-indigo-500"></span>
          <span class="text-slate-300 leading-relaxed font-medium">${pref}</span>
        </div>
        <button class="delete-pref-btn opacity-0 group-hover:opacity-100 p-1 hover:bg-slate-800 text-slate-500 hover:text-rose-400 rounded transition-all" data-index="${idx}">
          <i data-lucide="trash-2" class="w-3.5 h-3.5"></i>
        </button>
      `;
      prefContainer.appendChild(row);
    });
  }
  
  // Re-bind Lucide & Bind Delete Buttons
  lucide.createIcons();
  
  document.querySelectorAll('.delete-pref-btn').forEach(btn => {
    btn.addEventListener('click', (e) => {
      const idx = parseInt(btn.getAttribute('data-index'));
      p.user_preferences.splice(idx, 1);
      renderProfile();
      showToast('Preference removed. Save to apply.', 'info');
    });
  });
}

// Bind Profile Save and Actions
function initProfileActions() {
  // Save configurations
  document.getElementById('save-profile-btn').addEventListener('click', async () => {
    showLoading("Saving Profile Updates...");
    
    const weekdayWakeup = document.getElementById('prof-weekday-wakeup').value;
    const weekendWakeup = document.getElementById('prof-weekend-wakeup').value;
    const earliestBed = document.getElementById('prof-earliest-bedtime').value;
    const latestBed = document.getElementById('prof-latest-bedtime').value;
    
    const targetSri = parseFloat(document.getElementById('prof-target-sri').value);
    const extStrategy = document.getElementById('prof-extension-strategy').value;
    const weekendCatchup = document.getElementById('prof-weekend-catchup').value === 'true';
    
    const updates = {
      user_constraints: {
        weekday_wakeup_time: weekdayWakeup,
        weekend_wakeup_time: weekendWakeup,
        earliest_bedtime: earliestBed,
        latest_bedtime: latestBed
      },
      active_habit_goals: {
        target_sleep_regularity_index: targetSri,
        sleep_extension_strategy: extStrategy,
        weekend_catchup_allowed: weekendCatchup
      },
      user_preferences: state.profile.user_preferences
    };
    
    if (state.demoMode) {
      // Offline local update
      state.profile = { ...state.profile, ...updates };
      setTimeout(() => {
        hideLoading();
        renderProfile();
        showToast('Profile updated locally (Demo Mode).');
      }, 500);
      return;
    }
    
    try {
      const res = await fetch(`${API_BASE}/profile`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ updates })
      });
      
      if (res.ok) {
        state.profile = await res.json();
        renderProfile();
        showToast('Profile updated successfully.');
      } else {
        showToast('Failed to update profile configurations.', 'error');
      }
    } catch (e) {
      showToast('Error connecting to backend.', 'error');
      console.error(e);
    } finally {
      hideLoading();
    }
  });
  
  // Slider Value feedback
  const slider = document.getElementById('prof-target-sri');
  const sliderVal = document.getElementById('sri-slider-val');
  slider.addEventListener('input', () => {
    sliderVal.textContent = slider.value;
  });
  
  // Add preference
  const addPrefInput = document.getElementById('add-pref-input');
  const addPrefBtn = document.getElementById('add-pref-btn');
  const addPrefFunc = () => {
    const val = addPrefInput.value.trim();
    if (!val) return;
    state.profile.user_preferences.push(val);
    addPrefInput.value = '';
    renderProfile();
    showToast('Preference added. Save to apply.', 'info');
  };
  
  addPrefBtn.addEventListener('click', addPrefFunc);
  addPrefInput.addEventListener('keypress', (e) => {
    if (e.key === 'Enter') {
      addPrefFunc();
    }
  });
}

// Render a chat message in the UI
function appendChatMessage(sender, text, isMarkdown = false) {
  const container = document.getElementById('chat-messages');
  const wrapper = document.createElement('div');
  wrapper.className = `flex items-start space-x-3.5 animate-fadeIn`;
  
  const isAdvisor = sender === 'advisor';
  
  // Avatar
  const avatar = document.createElement('div');
  avatar.className = `w-9 h-9 rounded-xl flex items-center justify-center shrink-0`;
  if (isAdvisor) {
    avatar.className += ' bg-indigo-500/10 border border-indigo-500/30 text-indigo-400';
    avatar.innerHTML = `<i data-lucide="brain-circuit" class="w-5 h-5"></i>`;
  } else {
    avatar.className += ' bg-slate-800 border border-slate-700 text-slate-300';
    avatar.innerHTML = `<i data-lucide="user" class="w-5 h-5"></i>`;
  }
  
  // Message text body
  const body = document.createElement('div');
  body.className = `border rounded-2xl p-4 max-w-[85%] text-sm leading-relaxed`;
  if (isAdvisor) {
    body.className += ' bg-[#161C2C]/40 border-glassBorder text-slate-300';
  } else {
    body.className += ' bg-indigo-600/10 border-indigo-500/20 text-indigo-200 rounded-tr-none';
  }
  
  if (isMarkdown) {
    // Simple narrative markdown-to-html conversion for headers and bullet points
    let html = text
      .replace(/\n\n/g, '</p><p class="mt-2">')
      .replace(/\n- (.*)/g, '<li class="ml-4 list-disc mt-1">$1</li>')
      .replace(/\*\*([^*]+)\*\*/g, '<strong>$1</strong>');
    
    // Clean list wrapping
    if (html.includes('<li')) {
      html = html.replace(/(<li.*<\/li>)/s, '<ul class="my-2">$1</ul>');
    }
    
    body.innerHTML = `<p>${html}</p>`;
  } else {
    body.textContent = text;
  }
  
  wrapper.appendChild(avatar);
  wrapper.appendChild(body);
  container.appendChild(wrapper);
  
  // Auto-scroll
  container.scrollTop = container.scrollHeight;
  
  // Render icons
  lucide.createIcons();
}

// Initial chat / advice actions
function initChatActions() {
  const getInitialBtn = document.getElementById('get-initial-advice-btn');
  const chatForm = document.getElementById('chat-form');
  const chatInput = document.getElementById('chat-input');
  
  // Fetch initial advisor report
  getInitialBtn.addEventListener('click', async () => {
    getInitialBtn.remove();
    appendChatMessage('user', 'Fetch today\'s clinical sleep quality report and action plan.');
    
    // Typing indicator
    const typingId = showTypingIndicator();
    
    if (state.demoMode) {
      setTimeout(() => {
        removeTypingIndicator(typingId);
        appendChatMessage('advisor', MOCK_ADVICE, true);
        state.chatHistory.push({ sender: 'advisor', text: MOCK_ADVICE });
      }, 1500);
      return;
    }
    
    try {
      const res = await fetch(`${API_BASE}/advise`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          session_id: state.chatSessionId
        })
      });
      
      removeTypingIndicator(typingId);
      
      if (res.ok) {
        const data = await res.json();
        appendChatMessage('advisor', data.advice, true);
        state.chatHistory.push({ sender: 'advisor', text: data.advice });
        
        // Handle LLM auto-applied updates
        if (data.updates_applied) {
          state.profile = data.current_profile;
          renderProfile();
          document.getElementById('ai-update-alert').classList.remove('hidden');
          showToast('Sleep Advisor has adjusted your habit profile!', 'info');
        }
      } else {
        appendChatMessage('advisor', 'Apologies, I encountered an issue fetching today\'s report. Please try again.');
      }
    } catch (e) {
      removeTypingIndicator(typingId);
      appendChatMessage('advisor', 'Unable to reach the AI Sleep Advisor. Please verify that your Gemini API key is configured or switch to Demo Mode.');
      console.error(e);
    }
  });
  
  // Send message
  chatForm.addEventListener('submit', async (e) => {
    e.preventDefault();
    const msg = chatInput.value.trim();
    if (!msg) return;
    
    chatInput.value = '';
    appendChatMessage('user', msg);
    state.chatHistory.push({ sender: 'user', text: msg });
    
    const typingId = showTypingIndicator();
    
    if (state.demoMode) {
      setTimeout(() => {
        removeTypingIndicator(typingId);
        let resp = "Based on clinical sleep science (Van Dongen 2003), continuing this pattern will degrade your PVT cognitive lapses. Try to adhere to your weekday wakeup limit. I've noted your preferences about sleeping goals and target boundaries.";
        if (msg.toLowerCase().includes('debt')) {
          resp = "Your sleep debt stands at 3.2 hours. Grounded in Nedeltcheva (2010), this restriction causes a 25% muscle catabolic wasting penalty during caloric deficit. Focus on sleeping 8.5 hours tonight to restore fat burning capability.";
        } else if (msg.toLowerCase().includes('fatigue') || msg.toLowerCase().includes('active')) {
          resp = "Your 185 active minutes yesterday triggered a 1.0 hour extension in your dynamic sleep target to assist glycogen resynthesis and recovery. If fatigue persists, consider shortening the weekday wakeup window gradually.";
        }
        appendChatMessage('advisor', resp, true);
        state.chatHistory.push({ sender: 'advisor', text: resp });
      }, 1200);
      return;
    }
    
    try {
      const res = await fetch(`${API_BASE}/chat`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          session_id: state.chatSessionId,
          message: msg
        })
      });
      
      removeTypingIndicator(typingId);
      
      if (res.ok) {
        const data = await res.json();
        appendChatMessage('advisor', data.advice, true);
        state.chatHistory.push({ sender: 'advisor', text: data.advice });
        
        // Handle LLM auto-applied updates
        if (data.updates_applied) {
          state.profile = data.current_profile;
          renderProfile();
          document.getElementById('ai-update-alert').classList.remove('hidden');
          showToast('Sleep Advisor has adjusted your habit profile!', 'info');
        }
      } else {
        appendChatMessage('advisor', 'Failed to retrieve response from the advisor.');
      }
    } catch (e) {
      removeTypingIndicator(typingId);
      appendChatMessage('advisor', 'Network connection error. Check if the server is active.');
      console.error(e);
    }
  });
  
  // Quick Prompt buttons
  document.querySelectorAll('.quick-prompt-btn').forEach(btn => {
    btn.addEventListener('click', () => {
      // Change tab to chat if not active
      document.querySelector('[data-tab="chat"]').click();
      
      // Submit the text
      chatInput.value = btn.textContent.trim();
      chatForm.dispatchEvent(new Event('submit'));
    });
  });
  
  // Reset chat session
  document.getElementById('reset-chat-btn').addEventListener('click', async () => {
    if (!confirm('Are you sure you want to clear this conversation history?')) return;
    
    // Clear DOM message list except greeting
    const msgContainer = document.getElementById('chat-messages');
    msgContainer.innerHTML = `
      <div class="flex items-start space-x-3.5">
        <div class="w-9 h-9 rounded-xl bg-indigo-500/10 border border-indigo-500/30 flex items-center justify-center text-indigo-400 shrink-0">
          <i data-lucide="brain-circuit" class="w-5 h-5"></i>
        </div>
        <div class="bg-[#161C2C]/40 border border-glassBorder rounded-2xl rounded-tl-none p-4 max-w-[85%]">
          <p class="text-sm leading-relaxed text-slate-300">
            Hi, I am your <strong>SomnoSight AI Advisor</strong>. I analyze your Google Health metrics, match them with your constraints and habits, and synthesize advice grounded in peer-reviewed scientific studies.
          </p>
          <p class="text-sm leading-relaxed text-slate-300 mt-2">
            Click the button below to fetch today's clinical report, or ask me anything directly!
          </p>
          <button id="get-initial-advice-btn" class="mt-4 flex items-center space-x-2 px-4 py-2 bg-indigo-600 hover:bg-indigo-500 text-white rounded-xl text-xs font-semibold shadow-lg shadow-indigo-600/20 hover:shadow-indigo-500/30 active:scale-95 transition-all">
            <i data-lucide="sparkles" class="w-3.5 h-3.5"></i>
            <span>Fetch Sleep Analysis</span>
          </button>
        </div>
      </div>
    `;
    
    // Hide smart update alert
    document.getElementById('ai-update-alert').classList.add('hidden');
    
    state.chatHistory = [];
    state.chatSessionId = 'session_' + Math.random().toString(36).substring(2, 11);
    
    // Re-bind the dynamically added initial advice button
    initChatActions();
    lucide.createIcons();
    
    if (state.demoMode) {
      showToast('Conversation session cleared locally.');
      return;
    }
    
    try {
      await fetch(`${API_BASE}/chat/reset`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ session_id: state.chatSessionId })
      });
      showToast('Advisor conversation session reset.');
    } catch (e) {
      console.error('Failed to reset chat on backend', e);
    }
  });
  
  // Smart update banner action button
  document.getElementById('view-profile-alert-btn').addEventListener('click', () => {
    // Navigate to profile tab
    document.querySelector('[data-tab="profile"]').click();
    document.getElementById('ai-update-alert').classList.add('hidden');
    
    // Highlight profile container temporarily
    const configPanel1 = document.getElementById('prof-weekday-wakeup').closest('.bg-glass');
    const configPanel2 = document.getElementById('prof-target-sri').closest('.bg-glass');
    
    configPanel1.classList.add('ring-2', 'ring-indigo-500/50');
    configPanel2.classList.add('ring-2', 'ring-indigo-500/50');
    
    setTimeout(() => {
      configPanel1.classList.remove('ring-2', 'ring-indigo-500/50');
      configPanel2.classList.remove('ring-2', 'ring-indigo-500/50');
    }, 2000);
  });
}

function showTypingIndicator() {
  const container = document.getElementById('chat-messages');
  const typingId = 'typing_' + Date.now();
  const wrapper = document.createElement('div');
  wrapper.id = typingId;
  wrapper.className = `flex items-start space-x-3.5 animate-pulse`;
  wrapper.innerHTML = `
    <div class="w-9 h-9 rounded-xl bg-indigo-500/10 border border-indigo-500/30 flex items-center justify-center text-indigo-400 shrink-0">
      <i data-lucide="brain-circuit" class="w-5 h-5"></i>
    </div>
    <div class="bg-[#161C2C]/40 border border-glassBorder rounded-2xl rounded-tl-none p-4 max-w-[85%]">
      <div class="flex space-x-1.5 py-1.5 px-1 items-center">
        <span class="w-2.5 h-2.5 rounded-full bg-slate-500 animate-bounce"></span>
        <span class="w-2.5 h-2.5 rounded-full bg-slate-500 animate-bounce [animation-delay:0.2s]"></span>
        <span class="w-2.5 h-2.5 rounded-full bg-slate-500 animate-bounce [animation-delay:0.4s]"></span>
      </div>
    </div>
  `;
  container.appendChild(wrapper);
  container.scrollTop = container.scrollHeight;
  lucide.createIcons();
  return typingId;
}

function removeTypingIndicator(id) {
  const elem = document.getElementById(id);
  if (elem) elem.remove();
}

// Toggle between Live API and Demo Mode
function toggleDemoMode(enable) {
  state.demoMode = enable;
  const slider = document.getElementById('demo-mode-slider');
  const toggle = document.getElementById('demo-mode-toggle');
  
  if (enable) {
    toggle.classList.remove('bg-slate-700');
    toggle.classList.add('bg-indigo-600');
    slider.className = slider.className.replace('translate-x-0', 'translate-x-5');
    showToast('Demo Mode activated with mock data.', 'info');
  } else {
    toggle.classList.remove('bg-indigo-600');
    toggle.classList.add('bg-slate-700');
    slider.className = slider.className.replace('translate-x-5', 'translate-x-0');
    showToast('Connected to Live backend.', 'success');
  }
  
  // Reload dashboard and profile with new state
  refreshData();
}

// Reload entire app data
async function refreshData(days = 7) {
  showLoading("Fetching Advisor Metrics...");
  
  // 1. Fetch
  await fetchProfile();
  await fetchMetrics(days);
  
  // 2. Render
  renderProfile();
  renderDashboard();
  renderResearch();
  updateCharts(days);
  
  hideLoading();
}

// Initialize Application
async function initApp() {
  showLoading("Booting SomnoSight AI...");
  
  // Check API health
  const isBackendHealthy = await checkBackendHealth();
  
  // If backend is down, start in Demo Mode immediately
  state.demoMode = !isBackendHealthy;
  
  // Sync toggle button slider UI
  const slider = document.getElementById('demo-mode-slider');
  const toggle = document.getElementById('demo-mode-toggle');
  if (state.demoMode) {
    toggle.classList.remove('bg-slate-700');
    toggle.classList.add('bg-indigo-600');
    slider.className = slider.className.replace('translate-x-0', 'translate-x-5');
  }
  
  // Initialize panels & actions
  initTabs();
  initProfileActions();
  initChatActions();
  
  // Bind Demo toggle click
  toggle.addEventListener('click', () => {
    toggleDemoMode(!state.demoMode);
  });
  
  // Bind Day Filter buttons
  const daysBtn7 = document.getElementById('days-btn-7');
  const daysBtn14 = document.getElementById('days-btn-14');
  const daysBtn30 = document.getElementById('days-btn-30');
  
  const clearDaysBtnClasses = () => {
    [daysBtn7, daysBtn14, daysBtn30].forEach(btn => {
      btn.className = 'px-2.5 py-1 text-xs font-semibold rounded-md bg-slate-800 text-slate-400 border border-glassBorder hover:bg-slate-700/50';
    });
  };
  
  daysBtn7.addEventListener('click', () => {
    clearDaysBtnClasses();
    daysBtn7.className = 'px-2.5 py-1 text-xs font-semibold rounded-md bg-indigo-500/20 text-indigo-400 border border-indigo-500/30';
    refreshData(7);
  });
  daysBtn14.addEventListener('click', () => {
    clearDaysBtnClasses();
    daysBtn14.className = 'px-2.5 py-1 text-xs font-semibold rounded-md bg-indigo-500/20 text-indigo-400 border border-indigo-500/30';
    refreshData(14);
  });
  daysBtn30.addEventListener('click', () => {
    clearDaysBtnClasses();
    daysBtn30.className = 'px-2.5 py-1 text-xs font-semibold rounded-md bg-indigo-500/20 text-indigo-400 border border-indigo-500/30';
    refreshData(30);
  });
  
  // Periodic health check (every 10s)
  setInterval(checkBackendHealth, 10000);
  
  // Initial fetch and render
  await refreshData();
}

// Start
document.addEventListener('DOMContentLoaded', initApp);
