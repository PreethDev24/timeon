const state = {
  snapshot: null,
  query: "",
};

const els = {
  lampWrap: document.getElementById("lamp-wrap"),
  kicker: document.getElementById("kicker"),
  title: document.getElementById("status-title"),
  copy: document.getElementById("status-copy"),
  watchList: document.getElementById("watch-list"),
  emptyWatch: document.getElementById("empty-watch"),
  appList: document.getElementById("app-list"),
  search: document.getElementById("search"),
  pause: document.getElementById("btn-pause"),
  holdNow: document.getElementById("btn-hold-now"),
  timerReadout: document.getElementById("timer-readout"),
  timerRow: document.getElementById("timer-row"),
  presetList: document.getElementById("preset-list"),
  presetName: document.getElementById("preset-name"),
  themeBtn: document.getElementById("btn-theme"),
  settings: document.getElementById("settings-panel"),
  settingTheme: document.getElementById("setting-theme"),
  settingPower: document.getElementById("setting-power"),
  settingBattery: document.getElementById("setting-battery"),
  settingBatteryPercent: document.getElementById("setting-battery-percent"),
  settingAutoUpdate: document.getElementById("setting-auto-update"),
  updateStatus: document.getElementById("update-status"),
  updateBanner: document.getElementById("update-banner"),
  updateBannerText: document.getElementById("update-banner-text"),
};

function iconHtml(app) {
  if (app.icon) {
    return `<img src="${app.icon}" alt="" />`;
  }
  const letter = (app.name || "?").slice(0, 1).toUpperCase();
  return `<div class="icon-fallback">${letter}</div>`;
}

function matches(app, query) {
  if (!query) return true;
  const hay = `${app.name} ${app.title} ${app.process}`.toLowerCase();
  return hay.includes(query);
}

function formatRemaining(seconds) {
  const total = Math.max(0, Number(seconds) || 0);
  const hours = Math.floor(total / 3600);
  const minutes = Math.floor((total % 3600) / 60);
  const secs = total % 60;
  if (hours) return `${hours}h ${String(minutes).padStart(2, "0")}m left`;
  return `${minutes}:${String(secs).padStart(2, "0")} left`;
}

function applyTheme(theme) {
  const next = theme === "light" ? "light" : "dark";
  document.documentElement.dataset.theme = next;
  els.themeBtn.textContent = next === "dark" ? "Light" : "Dark";
}

function powerCopy(mode) {
  if (mode === "display") return "The screen will stay on.";
  if (mode === "sleep") return "The computer will not go to sleep.";
  return "The screen stays on and the computer will not sleep.";
}

function watchStatus(app) {
  if (!app.open) return "Not running";
  if (app.rule === "focused") return app.focused ? "In front now" : "Waiting until in front";
  return "Open now";
}

function render(snapshot) {
  state.snapshot = snapshot;
  const holding = snapshot.holding;
  const watching = snapshot.watching || [];
  const activeNames = snapshot.activeNames || [];
  const update = snapshot.update || {};

  applyTheme(snapshot.theme);
  els.lampWrap.classList.toggle("is-on", holding);
  els.pause.textContent = snapshot.enabled ? "Pause holds" : "Resume holds";
  els.holdNow.textContent = snapshot.holdNow ? "Stop hold now" : "Hold now";
  els.holdNow.classList.toggle("is-on", Boolean(snapshot.holdNow));
  els.timerReadout.textContent = snapshot.timerActive
    ? formatRemaining(snapshot.timerRemaining)
    : "No timer";
  els.timerRow.querySelectorAll("[data-timer]").forEach((button) => {
    const minutes = Number(button.dataset.timer);
    const selected = minutes === 0 ? !snapshot.timerActive : false;
    button.classList.toggle("is-active", selected);
  });

  if (snapshot.batteryBlocked) {
    els.kicker.textContent = "Battery cutoff";
    els.title.textContent = "Holds paused for battery";
    els.copy.textContent = `Battery is at ${snapshot.battery?.percent ?? "?"}% on battery power, so TimeOn released the hold.`;
  } else if (!snapshot.enabled) {
    els.kicker.textContent = "Paused";
    els.title.textContent = "Holds are paused";
    els.copy.textContent =
      "Your selected apps, Hold now, and timer are saved. Resume when you want TimeOn to keep the screen awake again.";
  } else if (holding) {
    els.kicker.textContent = "Holding awake";
    els.title.textContent = "Screen stays on";
    if (snapshot.holdNow) {
      els.copy.textContent = `Hold now is on. ${powerCopy(snapshot.powerMode)}`;
    } else if (snapshot.timerActive) {
      els.copy.textContent = `Timer is running. ${powerCopy(snapshot.powerMode)}`;
    } else {
      els.copy.textContent =
        activeNames.length === 1
          ? `${activeNames[0]} is keeping this hold active. ${powerCopy(snapshot.powerMode)}`
          : `${activeNames.join(", ")} are keeping this hold active. ${powerCopy(snapshot.powerMode)}`;
    }
  } else if (watching.length || snapshot.holdNow || snapshot.timerActive) {
    els.kicker.textContent = "Standing by";
    els.title.textContent = "Waiting for your app";
    els.copy.textContent =
      "Watched apps are closed or not in front. The screen can time out until a rule matches again.";
  } else {
    els.kicker.textContent = "Idle";
    els.title.textContent = "Choose an app";
    els.copy.textContent =
      "Pick something you are using, or use Hold now. TimeOn keeps this computer awake while a hold is active.";
  }

  const editingWatch = document.activeElement && els.watchList.contains(document.activeElement);
  if (!editingWatch) {
  els.watchList.innerHTML = watching
    .map(
      (app) => `
      <li class="watch-item">
        ${iconHtml(app)}
        <div>
          <strong>${escapeHtml(app.name)}</strong>
          <span>${escapeHtml(watchStatus(app))}</span>
        </div>
        <select data-rule="${escapeAttr(app.path)}" title="When to hold">
          <option value="running" ${app.rule === "running" ? "selected" : ""}>While open</option>
          <option value="focused" ${app.rule === "focused" ? "selected" : ""}>While in front</option>
        </select>
        <button data-remove="${escapeAttr(app.path)}" title="Stop watching">×</button>
      </li>`
    )
    .join("");
  }
  els.emptyWatch.classList.toggle("hidden", watching.length > 0);
  els.watchList.classList.toggle("hidden", watching.length === 0);

  const presets = snapshot.presets || [];
  els.presetList.innerHTML = presets.length
    ? presets
        .map(
          (preset) => `
          <span class="preset-chip">
            <button data-apply-preset="${escapeAttr(preset.id)}">${escapeHtml(preset.name)}</button>
            <button data-delete-preset="${escapeAttr(preset.id)}" title="Delete preset">×</button>
          </span>`
        )
        .join("")
    : `<span class="empty-watch">No presets yet.</span>`;

  if (document.activeElement !== els.settingTheme) els.settingTheme.value = snapshot.theme || "dark";
  if (document.activeElement !== els.settingPower) els.settingPower.value = snapshot.powerMode || "both";
  els.settingBattery.checked = Boolean(snapshot.batteryCutoffEnabled);
  if (document.activeElement !== els.settingBatteryPercent) {
    els.settingBatteryPercent.value = snapshot.batteryCutoffPercent || 20;
  }
  els.settingAutoUpdate.checked = Boolean(snapshot.autoUpdate);
  els.updateStatus.textContent =
    update.message || `TimeOn ${snapshot.version || update.current || "1.2.0"}`;

  const showBanner = Boolean(update.available);
  els.updateBanner.classList.toggle("hidden", !showBanner);
  if (showBanner) {
    els.updateBannerText.textContent = `TimeOn ${update.latest} is available.`;
  }

  const query = state.query.trim().toLowerCase();
  const apps = (snapshot.apps || []).filter((app) => matches(app, query));
  if (!apps.length) {
    els.appList.innerHTML = `<p class="empty-watch">No matching apps are open right now.</p>`;
    return;
  }

  els.appList.innerHTML = apps
    .map(
      (app) => `
      <div class="app-row ${app.watched ? "is-watched" : ""}" data-toggle="${escapeAttr(app.path)}" role="button" tabindex="0">
        ${iconHtml(app)}
        <div>
          <strong>${escapeHtml(app.name)}</strong>
          <span>${app.open ? "Open" : "Closed"} · ${app.watched ? "Watching" : "Keep awake"} · ${escapeHtml(app.title || app.process)}</span>
        </div>
      </div>`
    )
    .join("");
}

function escapeHtml(value) {
  return String(value ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;");
}

function escapeAttr(value) {
  return escapeHtml(value).replaceAll("'", "&#39;");
}

async function refresh() {
  if (!window.pywebview?.api) return;
  const snapshot = await window.pywebview.api.snapshot();
  render(snapshot);
}

async function togglePath(path) {
  await window.pywebview.api.toggle_watch(path);
  await refresh();
}

els.pause.addEventListener("click", async () => {
  const enabled = !(state.snapshot && state.snapshot.enabled);
  await window.pywebview.api.set_enabled(enabled);
  await refresh();
});

els.holdNow.addEventListener("click", async () => {
  const holdNow = !(state.snapshot && state.snapshot.holdNow);
  await window.pywebview.api.set_hold_now(holdNow);
  await refresh();
});

els.timerRow.addEventListener("click", async (event) => {
  const button = event.target.closest("[data-timer]");
  if (!button) return;
  await window.pywebview.api.set_timer(Number(button.dataset.timer));
  await refresh();
});

document.getElementById("btn-browse").addEventListener("click", async () => {
  await window.pywebview.api.browse_app();
  await refresh();
});

document.getElementById("btn-browse").addEventListener("keydown", async (event) => {
  if (event.key !== "Enter" && event.key !== " ") return;
  event.preventDefault();
  await window.pywebview.api.browse_app();
  await refresh();
});

els.search.addEventListener("input", () => {
  state.query = els.search.value;
  if (state.snapshot) render(state.snapshot);
});

els.appList.addEventListener("click", (event) => {
  const row = event.target.closest("[data-toggle]");
  if (row) togglePath(row.dataset.toggle);
});

els.appList.addEventListener("keydown", (event) => {
  if (event.key !== "Enter" && event.key !== " ") return;
  const row = event.target.closest("[data-toggle]");
  if (!row) return;
  event.preventDefault();
  togglePath(row.dataset.toggle);
});

els.watchList.addEventListener("click", (event) => {
  const button = event.target.closest("[data-remove]");
  if (button) {
    window.pywebview.api.remove_watch(button.dataset.remove).then(refresh);
  }
});

els.watchList.addEventListener("change", (event) => {
  const select = event.target.closest("[data-rule]");
  if (select) {
    window.pywebview.api.set_app_rule(select.dataset.rule, select.value).then(refresh);
  }
});

els.presetList.addEventListener("click", (event) => {
  const apply = event.target.closest("[data-apply-preset]");
  const remove = event.target.closest("[data-delete-preset]");
  if (apply) {
    window.pywebview.api.apply_preset(apply.dataset.applyPreset).then(refresh);
  } else if (remove) {
    window.pywebview.api.delete_preset(remove.dataset.deletePreset).then(refresh);
  }
});

document.getElementById("btn-save-preset").addEventListener("click", async () => {
  const name = els.presetName.value.trim();
  if (!name) return;
  await window.pywebview.api.save_preset(name);
  els.presetName.value = "";
  await refresh();
});

document.getElementById("btn-settings").addEventListener("click", () => {
  els.settings.classList.remove("hidden");
});

document.getElementById("btn-close-settings").addEventListener("click", () => {
  els.settings.classList.add("hidden");
});

els.settings.addEventListener("click", (event) => {
  if (event.target === els.settings) els.settings.classList.add("hidden");
});

els.themeBtn.addEventListener("click", async () => {
  const next = document.documentElement.dataset.theme === "light" ? "dark" : "light";
  await window.pywebview.api.set_theme(next);
  await refresh();
});

els.settingTheme.addEventListener("change", async () => {
  await window.pywebview.api.set_theme(els.settingTheme.value);
  await refresh();
});

els.settingPower.addEventListener("change", async () => {
  await window.pywebview.api.set_power_mode(els.settingPower.value);
  await refresh();
});

els.settingBattery.addEventListener("change", async () => {
  await window.pywebview.api.set_battery_cutoff(
    els.settingBattery.checked,
    Number(els.settingBatteryPercent.value)
  );
  await refresh();
});

els.settingBatteryPercent.addEventListener("change", async () => {
  await window.pywebview.api.set_battery_cutoff(
    els.settingBattery.checked,
    Number(els.settingBatteryPercent.value)
  );
  await refresh();
});

els.settingAutoUpdate.addEventListener("change", async () => {
  await window.pywebview.api.set_auto_update(els.settingAutoUpdate.checked);
  await refresh();
});

document.getElementById("btn-check-update").addEventListener("click", async () => {
  els.updateStatus.textContent = "Checking for updates…";
  await window.pywebview.api.check_update();
  await refresh();
});

document.getElementById("btn-install-update").addEventListener("click", async () => {
  await window.pywebview.api.install_update();
  await refresh();
});

document.getElementById("btn-open-releases").addEventListener("click", async () => {
  await window.pywebview.api.open_releases();
});

window.addEventListener("pywebviewready", () => {
  refresh();
  setInterval(refresh, 1000);
});
