// Runs the mdresume Python package off the main thread, so typing stays smooth.
import { loadPyodide } from "https://cdn.jsdelivr.net/pyodide/v314.0.8/full/pyodide.mjs";

async function start() {
  const [pyodide, response] = await Promise.all([
    loadPyodide({ packages: ["pyyaml", "jinja2"] }),
    fetch("python.zip"),
  ]);
  if (!response.ok) throw new Error(`python.zip: ${response.status}`);
  pyodide.unpackArchive(await response.arrayBuffer(), "zip", { extractDir: "/app" });
  return pyodide.runPython(`
import json, sys
sys.path.insert(0, "/app")
from mdresume.web import build
lambda *args: json.dumps(build(*args))
`);
}

const ready = start();
ready.then(
  () => postMessage({ type: "ready" }),
  (error) => postMessage({ type: "failed", message: String(error.message || error) }),
);

onmessage = async ({ data }) => {
  const build = await ready;
  let result;
  try {
    result = JSON.parse(build(data.markdown, data.css, data.theme, data.version));
  } catch (error) {
    result = { error: `Unexpected problem: ${String(error.message || error).trim().split("\n").pop()}` };
  }
  postMessage({ type: "built", result });
};
