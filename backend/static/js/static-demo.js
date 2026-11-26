/* Статическое демо (GitHub Pages): Pyodide-раннер и клиентские фильтры. */
const INIT_TIMEOUT_MS = 120000;
const VERDICT_LABELS = {
  OK: "Принято",
  WA: "Неверный ответ",
  RE: "Ошибка выполнения",
  TLE: "Превышено время",
  CE: "Ошибка компиляции",
};
const VERDICT_BADGES = {
  OK: "badge-ok",
  WA: "badge-err",
  RE: "badge-err",
  TLE: "badge-warn",
  CE: "badge-warn",
};

function normalizeOutput(text) {
  return String(text == null ? "" : text)
    .replace(/\r\n?/g, "\n")
    .split("\n")
    .map((line) => line.replace(/[ \t]+$/g, ""))
    .join("\n")
    .replace(/\n+$/g, "");
}

function escapeHtml(text) {
  return String(text == null ? "" : text).replace(/[&<>"']/g, (ch) => {
    switch (ch) {
      case "&":
        return "&amp;";
      case "<":
        return "&lt;";
      case ">":
        return "&gt;";
      case '"':
        return "&quot;";
      default:
        return "&#39;";
    }
  });
}

class PyodideRunner {
  constructor() {
    this.worker = null;
    this.ready = null;
    this.seq = 0;
    this.pending = new Map();
    this.initTimer = null;
  }

  _spawn() {
    this.worker = new Worker(new URL("./pyodide-worker.js", import.meta.url));
    this.worker.onmessage = (event) => this._onMessage(event.data || {});
    this.worker.onerror = (event) => {
      this._rejectReady(new Error(event.message || "worker error"));
      this.reset();
    };
  }

  _onMessage(message) {
    if (message.type === "ready") {
      clearTimeout(this.initTimer);
      this.initTimer = null;
      if (this._resolveReady) this._resolveReady();
      this._resolveReady = null;
      this._rejectReady = null;
      return;
    }
    if (message.type === "init-error") {
      clearTimeout(this.initTimer);
      this.initTimer = null;
      if (this._rejectReady) this._rejectReady(new Error(message.message || "Pyodide error"));
      this._resolveReady = null;
      this._rejectReady = null;
      return;
    }
    if (message.type === "result") {
      const resolve = this.pending.get(message.id);
      if (resolve) {
        this.pending.delete(message.id);
        resolve(message);
      }
    }
  }

  async _ensureReady() {
    if (this.ready) return this.ready;
    this._spawn();
    this.ready = new Promise((resolve, reject) => {
      this._resolveReady = resolve;
      this._rejectReady = reject;
      this.initTimer = setTimeout(
        () => reject(new Error("Pyodide не загрузился за 120 секунд")),
        INIT_TIMEOUT_MS,
      );
      this.worker.postMessage({ type: "init" });
    });
    this.ready.catch(() => this.reset());
    return this.ready;
  }

  async run(code, stdin, timeoutMs) {
    await this._ensureReady();
    return new Promise((resolve) => {
      const id = ++this.seq;
      this.pending.set(id, resolve);
      this.worker.postMessage({ type: "run", id, code, stdin });
      setTimeout(() => {
        if (!this.pending.has(id)) return;
        this.pending.delete(id);
        this.reset();
        resolve({ ok: false, stdout: "", stderr: "", error: "", timeout: true });
      }, timeoutMs);
    });
  }

  reset() {
    clearTimeout(this.initTimer);
    this.initTimer = null;
    this._resolveReady = null;
    this._rejectReady = null;
    if (this.worker) {
      this.worker.terminate();
      this.worker = null;
    }
    this.ready = null;
    const pending = Array.from(this.pending.values());
    this.pending.clear();
    pending.forEach((resolve) => {
      resolve({ ok: false, stdout: "", stderr: "", error: "worker reset" });
    });
  }
}

function classify(test, result) {
  if (result.timeout) return "TLE";
  if (!result.ok) return /SyntaxError/.test(result.error || "") ? "CE" : "RE";
  return normalizeOutput(result.stdout) === normalizeOutput(test.expected_stdout) ? "OK" : "WA";
}

function renderResults(host, rows, elapsed) {
  const failed = rows.find((row) => row.verdict !== "OK");
  const overall = failed ? failed.verdict : "OK";
  const passed = rows.filter((row) => row.verdict === "OK").length;

  let html =
    '<div class="flex items-center justify-between gap-2">' +
    '<span class="badge ' + VERDICT_BADGES[overall] + '">' + VERDICT_LABELS[overall] + "</span>" +
    '<span class="text-xs text-muted">' + passed + " / " + rows.length + " тестов · " +
    elapsed.toFixed(1) + " с</span></div>";

  html += '<ul class="mt-3 divide-y divide-line text-sm">';
  rows.forEach((row) => {
    html +=
      '<li class="flex items-center justify-between gap-2 py-2">' +
      '<span class="text-xs text-muted">Тест ' + row.test.index +
      (row.test.is_sample ? " · пример" : "") + "</span>" +
      '<span class="badge ' + VERDICT_BADGES[row.verdict] + '">' +
      VERDICT_LABELS[row.verdict] + "</span></li>";
  });
  html += "</ul>";

  if (failed && failed.verdict === "WA") {
    html +=
      '<details class="mt-3"><summary class="cursor-pointer text-sm font-medium">' +
      "Показать diff по первому упавшему тесту</summary>" +
      '<div class="mt-2 grid gap-2 sm:grid-cols-2">' +
      '<div><p class="mb-1 text-xs text-muted">Ожидалось</p><pre class="code-block">' +
      escapeHtml(failed.test.expected_stdout) + "</pre></div>" +
      '<div><p class="mb-1 text-xs text-muted">Получено</p><pre class="code-block">' +
      escapeHtml(failed.result.stdout) + "</pre></div></div></details>";
  }

  if (failed && (failed.verdict === "RE" || failed.verdict === "CE")) {
    html +=
      '<details class="mt-3" open><summary class="cursor-pointer text-sm font-medium">' +
      "Подробности ошибки</summary><pre class=\"code-block mt-2\">" +
      escapeHtml(failed.result.error || failed.result.stderr) + "</pre></details>";
  }

  if (failed && failed.verdict === "TLE") {
    html +=
      '<p class="mt-3 text-sm text-muted">Код не уложился в лимит времени. ' +
      "Проверьте циклы и чтение ввода.</p>";
  }

  host.innerHTML = html;
}

function initTaskRunner() {
  const form = document.getElementById("solution-form");
  const testsHost = document.getElementById("task-tests");
  if (!form || !form.hasAttribute("data-static-runner") || !testsHost) return;

  let tests = [];
  try {
    tests = JSON.parse(testsHost.textContent || "[]");
  } catch (error) {
    tests = [];
  }
  if (!tests.length) return;

  const results = document.getElementById("results");
  const area = document.getElementById("code");
  const button = document.getElementById("run-button");
  const perTestTimeout = Math.max(Number(form.dataset.timeLimit) || 2000, 8000);
  const runner = new PyodideRunner();
  let busy = false;

  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    if (busy || !results) return;

    const code = area ? area.value : "";
    if (!code.trim()) {
      results.innerHTML = '<p class="text-sm text-muted">Введите код решения.</p>';
      return;
    }

    busy = true;
    if (button) button.disabled = true;
    results.innerHTML =
      '<p class="text-sm text-muted">Загружаю Python… Первый запуск может занять 10–20 секунд.</p>';

    const started = performance.now();
    const rows = [];
    try {
      for (let index = 0; index < tests.length; index += 1) {
        if (index > 0) {
          results.innerHTML =
            '<p class="text-sm text-muted">Тест ' + (index + 1) + " из " + tests.length + "…</p>";
        }
        const result = await runner.run(code, tests[index].stdin, perTestTimeout);
        const verdict = classify(tests[index], result);
        rows.push({ test: tests[index], result, verdict });
        if (verdict === "CE" || verdict === "TLE") break;
      }
      renderResults(results, rows, (performance.now() - started) / 1000);
    } catch (error) {
      results.innerHTML =
        '<p class="text-sm text-muted">Не удалось запустить Python: ' +
        escapeHtml(error.message || error) + "</p>";
      runner.reset();
    } finally {
      busy = false;
      if (button) button.disabled = false;
    }
  });
}

function initStaticSave() {
  const button = document.querySelector("[data-static-save]");
  const area = document.getElementById("code");
  const form = document.getElementById("solution-form");
  const status = document.getElementById("draft-status");
  if (!button || !area || !form) return;

  button.addEventListener("click", () => {
    try {
      localStorage.setItem("draft:" + (form.dataset.taskSlug || ""), area.value);
    } catch (error) {
      /* приватный режим — не критично */
    }
    if (status) status.textContent = "Сохранено локально";
  });
}

function initCatalogFilters() {
  const form = document.getElementById("filters");
  const list = document.getElementById("task-list");
  if (!form || !form.hasAttribute("data-static-filters") || !list) return;

  const rows = Array.from(list.querySelectorAll("[data-task-row]"));
  if (!rows.length) return;

  const search = form.querySelector("#q");
  const difficulty = form.querySelector("#difficulty");
  const sort = form.querySelector("#sort");
  const count = document.getElementById("task-count");
  const params = new URLSearchParams(window.location.search);
  let section = params.get("section") || "";

  if (search && params.get("q")) search.value = params.get("q");
  if (difficulty && params.get("difficulty")) difficulty.value = params.get("difficulty");
  if (sort && params.get("sort")) sort.value = params.get("sort");

  function apply() {
    const term = (search ? search.value : "").trim().toLowerCase();
    const level = difficulty ? difficulty.value : "";
    let visible = 0;

    rows.forEach((row) => {
      const matchesSection = !section || row.dataset.section === section;
      const matchesLevel = !level || row.dataset.difficulty === level;
      const haystack = (
        row.dataset.title + " " + row.dataset.number + " " + row.dataset.slug
      ).toLowerCase();
      const matchesTerm = !term || haystack.indexOf(term) !== -1;
      const show = matchesSection && matchesLevel && matchesTerm;
      row.hidden = !show;
      if (show) visible += 1;
    });

    if (count) count.textContent = String(visible);

    const mode = sort ? sort.value : "number";
    const ordered = rows.slice().sort((a, b) => {
      if (mode === "difficulty") {
        return (
          Number(a.dataset.difficulty) - Number(b.dataset.difficulty) ||
          Number(a.dataset.number) - Number(b.dataset.number)
        );
      }
      if (mode === "newest") {
        return Number(b.dataset.created) - Number(a.dataset.created);
      }
      return Number(a.dataset.number) - Number(b.dataset.number);
    });
    const parent = rows[0].parentElement;
    ordered.forEach((row) => parent.appendChild(row));
  }

  form.addEventListener("submit", (event) => {
    event.preventDefault();
    apply();
  });
  if (search) search.addEventListener("input", apply);
  if (difficulty) difficulty.addEventListener("change", apply);
  if (sort) sort.addEventListener("change", apply);

  const sectionLinks = Array.from(document.querySelectorAll('a[href^="catalog.html"]'));
  sectionLinks.forEach((link) => {
    link.addEventListener("click", (event) => {
      const value = new URL(link.getAttribute("href"), window.location.href).searchParams.get(
        "section",
      );
      event.preventDefault();
      section = value || "";
      window.history.replaceState(
        null,
        "",
        section ? "catalog.html?section=" + encodeURIComponent(section) : "catalog.html",
      );
      sectionLinks.forEach((item) => item.classList.remove("bg-surface-2", "font-medium"));
      link.classList.add("bg-surface-2", "font-medium");
      apply();
    });
  });

  apply();
}

initTaskRunner();
initStaticSave();
initCatalogFilters();
