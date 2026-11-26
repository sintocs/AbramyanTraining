/* Интерфейсные улучшения: тема, горячие клавиши, черновики, htmx-обвязка. */
(function () {
  "use strict";

  const root = document.documentElement;
  const themeMeta = document.querySelector('meta[name="theme-color"]');

  function applyTheme(theme) {
    root.dataset.theme = theme;
    try {
      localStorage.setItem("theme", theme);
    } catch (error) {
      /* приватный режим — не критично */
    }
    if (themeMeta) {
      themeMeta.setAttribute("content", theme === "dark" ? "#121311" : "#fbfbfa");
    }
    document.dispatchEvent(new CustomEvent("themechange", { detail: { theme } }));
  }

  document.querySelectorAll("[data-theme-toggle]").forEach(function (button) {
    button.addEventListener("click", function () {
      applyTheme(root.dataset.theme === "dark" ? "light" : "dark");
    });
  });

  if (themeMeta) {
    themeMeta.setAttribute("content", root.dataset.theme === "dark" ? "#121311" : "#fbfbfa");
  }

  /* --- Шпаргалка ---------------------------------------------------------- */
  const dialog = document.getElementById("shortcuts-dialog");
  const openDialog = () => {
    if (dialog && typeof dialog.showModal === "function") dialog.showModal();
  };
  document.querySelectorAll("[data-shortcuts-open]").forEach(function (button) {
    button.addEventListener("click", openDialog);
  });
  document.querySelectorAll("[data-shortcuts-close]").forEach(function (button) {
    button.addEventListener("click", () => dialog && dialog.close());
  });

  /* --- Черновик в localStorage ------------------------------------------- */
  const codeArea = document.getElementById("code");
  const form = document.getElementById("solution-form");
  const taskSlug = form ? form.dataset.taskSlug || location.pathname : "";
  const localKey = "draft:" + taskSlug;

  if (codeArea) {
    try {
      const saved = localStorage.getItem(localKey);
      if (saved && !codeArea.value.trim()) {
        codeArea.value = saved;
        codeArea.dispatchEvent(new Event("input", { bubbles: true }));
      }
    } catch (error) {
      /* no-op */
    }

    let timer = null;
    codeArea.addEventListener("input", function () {
      if (timer) clearTimeout(timer);
      timer = setTimeout(function () {
        try {
          localStorage.setItem(localKey, codeArea.value);
        } catch (error) {
          /* no-op */
        }
      }, 600);
    });

    codeArea.addEventListener("keydown", function (event) {
      if (event.key === "Tab" && !event.shiftKey) {
        event.preventDefault();
        const start = codeArea.selectionStart;
        const end = codeArea.selectionEnd;
        codeArea.value = codeArea.value.slice(0, start) + "    " + codeArea.value.slice(end);
        codeArea.selectionStart = codeArea.selectionEnd = start + 4;
      }
    });
  }

  /* --- Горячие клавиши ---------------------------------------------------- */
  document.addEventListener("keydown", function (event) {
    const target = event.target;
    const typing =
      target instanceof HTMLElement &&
      (target.tagName === "INPUT" || target.tagName === "TEXTAREA" || target.isContentEditable);

    if (event.key === "?" && !typing) {
      event.preventDefault();
      openDialog();
      return;
    }

    if (!(event.ctrlKey || event.metaKey)) return;

    if (event.key === "Enter" && form) {
      event.preventDefault();
      form.requestSubmit();
      return;
    }

    if (event.key.toLowerCase() === "s" && form) {
      event.preventDefault();
      const saveButton = document.querySelector("[data-save-draft]");
      if (saveButton) {
        saveButton.click();
      } else {
        form.requestSubmit();
      }
    }
  });

  /* --- Идемпотентность запусков ------------------------------------------ */
  const tokenInput = document.querySelector('input[name="client_token"]');
  if (tokenInput && !tokenInput.value) {
    tokenInput.value =
      typeof crypto !== "undefined" && crypto.randomUUID
        ? crypto.randomUUID()
        : String(Date.now()) + "-" + Math.random().toString(16).slice(2);
  }

  /* --- htmx: CSRF и ошибки ----------------------------------------------- */
  function readCookie(name) {
    return document.cookie
      .split("; ")
      .map((part) => part.split("="))
      .filter((pair) => pair[0] === name)
      .map((pair) => decodeURIComponent(pair[1] || ""))[0];
  }

  document.body.addEventListener("htmx:configRequest", function (event) {
    const token = readCookie("csrftoken");
    if (token) event.detail.headers["X-CSRFToken"] = token;
  });

  document.body.addEventListener("htmx:responseError", function (event) {
    const status = event.detail.xhr.status;
    const message =
      status === 429
        ? "Слишком много запросов. Подождите минуту."
        : "Не удалось выполнить запрос. Попробуйте ещё раз.";
    showToast(message);
  });

  document.body.addEventListener("htmx:sendError", function () {
    showToast("Нет соединения с сервером. Черновик сохранён локально.");
  });

  function showToast(text) {
    const host = document.createElement("div");
    host.className = "fixed bottom-4 left-1/2 z-50 -translate-x-1/2";
    host.setAttribute("role", "status");
    host.innerHTML = '<div class="toast"></div>';
    host.firstElementChild.textContent = text;
    document.body.appendChild(host);
    setTimeout(() => host.remove(), 5000);
  }

  /* --- Офлайн ------------------------------------------------------------- */
  function setOnlineState() {
    document.body.classList.toggle("is-offline", !navigator.onLine);
  }
  window.addEventListener("online", setOnlineState);
  window.addEventListener("offline", setOnlineState);
  setOnlineState();
})();
