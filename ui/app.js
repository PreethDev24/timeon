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

function render(snapshot) {
  state.snapshot = snapshot;
  const holding = snapshot.holding;
  const watching = snapshot.watching || [];
  const openNames = snapshot.openNames || [];

  els.lampWrap.classList.toggle("is-on", holding);
  els.pause.textContent = snapshot.enabled ? "Pause holds" : "Resume holds";

  if (!watching.length) {
    els.kicker.textContent = "Idle";
    els.title.textContent = "Choose an app";
    els.copy.textContent =
      "Pick something you are using. While that app stays open, this screen will not time out.";
  } else if (!snapshot.enabled) {
    els.kicker.textContent = "Paused";
    els.title.textContent = "Holds are paused";
    els.copy.textContent =
      "Your selected apps are saved. Resume when you want TimeOn to keep the screen awake again.";
  } else if (holding) {
    els.kicker.textContent = "Holding awake";
    els.title.textContent = "Screen stays on";
    els.copy.textContent =
      openNames.length === 1
        ? `${openNames[0]} is open, so display timeout is blocked.`
        : `${openNames.join(", ")} are open, so display timeout is blocked.`;
  } else {
    els.kicker.textContent = "Standing by";
    els.title.textContent = "Waiting for your app";
    els.copy.textContent =
      "The selected app is closed. The screen can time out until you open it again.";
  }

  els.watchList.innerHTML = watching
    .map(
      (app) => `
      <li class="watch-item">
        ${iconHtml(app)}
        <div>
          <strong>${escapeHtml(app.name)}</strong>
          <span>${app.open ? "Open now" : "Not running"}</span>
        </div>
        <button data-remove="${escapeAttr(app.path)}" title="Stop watching">×</button>
      </li>`
    )
    .join("");
  els.emptyWatch.classList.toggle("hidden", watching.length > 0);
  els.watchList.classList.toggle("hidden", watching.length === 0);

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

window.addEventListener("pywebviewready", () => {
  refresh();
  setInterval(refresh, 1200);
});
