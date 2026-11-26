/* Pyodide в Web Worker: изолирует выполнение от UI и позволяет
   прервать зависший код через terminate(). */
const PYODIDE_BASE = "https://cdn.jsdelivr.net/pyodide/v0.26.4/full/";

let pyodidePromise = null;

function getPyodide() {
  if (!pyodidePromise) {
    importScripts(PYODIDE_BASE + "pyodide.js");
    pyodidePromise = loadPyodide({ indexURL: PYODIDE_BASE });
  }
  return pyodidePromise;
}

/* Обёртка подменяет stdin/stdout/stderr, ловит исключения и возвращает
   JSON, чтобы родительская страница показала вердикт и diff. */
const HARNESS = String.raw`
import io, json, sys, traceback

_out = io.StringIO()
_err = io.StringIO()
_old = (sys.stdin, sys.stdout, sys.stderr)
sys.stdin = io.StringIO(__user_stdin__)
sys.stdout = _out
sys.stderr = _err
_ok = True
_error = ""
try:
    exec(compile(__user_code__, "<solution>", "exec"), {"__name__": "__main__"})
except SystemExit:
    pass
except BaseException:
    _ok = False
    _error = traceback.format_exc(limit=4)
finally:
    sys.stdin, sys.stdout, sys.stderr = _old

json.dumps({"ok": _ok, "stdout": _out.getvalue(), "stderr": _err.getvalue(), "error": _error})
`;

self.onmessage = async (event) => {
  const data = event.data || {};

  if (data.type === "init") {
    try {
      await getPyodide();
      self.postMessage({ type: "ready" });
    } catch (error) {
      self.postMessage({ type: "init-error", message: String(error) });
    }
    return;
  }

  if (data.type !== "run") return;

  try {
    const pyodide = await getPyodide();
    pyodide.globals.set("__user_code__", String(data.code || ""));
    pyodide.globals.set("__user_stdin__", String(data.stdin || ""));
    const raw = await pyodide.runPythonAsync(HARNESS);
    const parsed = JSON.parse(raw);
    self.postMessage({ type: "result", id: data.id, ...parsed });
  } catch (error) {
    self.postMessage({
      type: "result",
      id: data.id,
      ok: false,
      stdout: "",
      stderr: "",
      error: String((error && error.message) || error),
    });
  }
};
