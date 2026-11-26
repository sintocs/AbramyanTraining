/* CodeMirror 6 с graceful fallback на обычную textarea.
   Модули грузятся с esm.sh; если сети нет — остаётся нативная textarea. */
const area = document.getElementById("code");

if (area && !area.dataset.enhanced) {
  area.dataset.enhanced = "1";
  enhance(area).catch(function () {
    delete area.dataset.enhanced;
  });
}

async function enhance(textarea) {
  const [{ EditorView, basicSetup }, { python }, { keymap }, { indentWithTab }, { Compartment }] =
    await Promise.all([
      import("https://esm.sh/codemirror@6.0.1"),
      import("https://esm.sh/@codemirror/lang-python@6.1.6"),
      import("https://esm.sh/@codemirror/view@6.34.1"),
      import("https://esm.sh/@codemirror/commands@6.6.2"),
      import("https://esm.sh/@codemirror/state@6.4.1"),
    ]);

  const themeCompartment = new Compartment();

  const view = new EditorView({
    parent: textarea.parentElement,
    doc: textarea.value,
    extensions: [
      basicSetup,
      python(),
      keymap.of([indentWithTab]),
      EditorView.lineWrapping,
      themeCompartment.of(themeExtension()),
      EditorView.updateListener.of(function (update) {
        if (!update.docChanged) return;
        textarea.value = update.state.doc.toString();
        textarea.dispatchEvent(new Event("input", { bubbles: true }));
      }),
    ],
  });

  textarea.hidden = true;
  textarea.setAttribute("aria-hidden", "true");
  textarea.tabIndex = -1;

  function themeExtension() {
    const dark = document.documentElement.dataset.theme === "dark";
    return EditorView.theme(
      {
        "&": {
          backgroundColor: dark ? "#161714" : "#f6f6f4",
          color: dark ? "#ececea" : "#1c1c1a",
          fontSize: "13px",
        },
        ".cm-content": { fontFamily: "JetBrains Mono, ui-monospace, Consolas, monospace" },
        ".cm-gutters": {
          backgroundColor: dark ? "#161714" : "#f6f6f4",
          color: dark ? "#a0a09a" : "#6b6b66",
          border: "none",
        },
        "&.cm-focused": { outline: "2px solid #3d5afe", outlineOffset: "1px" },
      },
      { dark: dark },
    );
  }

  document.addEventListener("themechange", function () {
    view.dispatch({ effects: themeCompartment.reconfigure(themeExtension()) });
  });

  window.addEventListener("beforeunload", function () {
    textarea.value = view.state.doc.toString();
  });
}
