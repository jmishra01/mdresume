import { showPages } from "./pages.js";

const $ = (id) => document.getElementById(id);
const editors = { markdown: $("markdown"), css: $("css") };
const page = $("page");
const PAGE_WIDTH = 860; // A4 plus a margin; the preview is scaled to fit its pane
// Avoids a flash of the resume before it is laid out as pages.
const WAITING = "<style>@media screen { .resume { visibility: hidden; } }</style>";
const APP_TITLE = document.title;

let built = null; // the last resume that built without an error
let busy = false;
let again = false;
let timer = 0;
let layOut = null; // set while a new preview waits to be shown as pages
let theme = recall("theme") || ""; // empty means the theme named in the file

// ---- Drafts, kept in this browser only ----

function recall(key) {
  try { return localStorage.getItem(`mdresume.${key}`); } catch { return null; }
}

function remember(key, value) {
  try {
    localStorage.setItem(`mdresume.${key}`, value);
  } catch {
    showError("This browser is not saving your draft. Use “Save Markdown” to keep it.");
  }
}

async function sample(name) {
  const response = await fetch(`sample-resume.${name}`);
  if (!response.ok) throw new Error(`sample-resume.${name}: ${response.status}`);
  return response.text();
}

// ---- Building ----

const worker = new Worker("worker.js", { type: "module" });
worker.onmessage = ({ data }) => {
  if (data.type === "failed") fail(data.message);
  if (data.type === "built") {
    busy = false;
    show(data.result);
    if (again) build();
  }
};
worker.onerror = (event) => fail(event.message || "the Python runtime could not be downloaded");

function fail(message) {
  $("status").hidden = false;
  $("status").textContent = `The preview could not start: ${message}. Check your connection and reload. Your text is safe.`;
}

function build() {
  clearTimeout(timer);
  again = busy;
  if (busy) return;
  busy = true;
  worker.postMessage({
    markdown: editors.markdown.value,
    css: editors.css.value,
    theme,
    version: $("version").value,
  });
}

function buildSoon() {
  clearTimeout(timer);
  timer = setTimeout(build, 200);
}

function showError(message) {
  $("error").textContent = message;
  $("error").hidden = !message;
}

function show(result) {
  showError(result.error || "");
  $("status").hidden = Boolean(built) || !result.error;
  if (result.error) {
    if (!built) $("status").textContent = "Fix the problem shown by the editor to see the preview.";
    return;
  }
  built = result;
  fill($("theme"), [["", "From the file"], ...result.themes.map((t) => [t, t])], theme);
  fill($("version"), [["", "Everything"], ...result.versions.map((v) => [v, v])], result.version);
  $("version-label").hidden = !result.versions.length;
  $("save-html").disabled = $("save-pdf").disabled = false;

  const scroll = page.contentWindow?.scrollY || 0;
  page.onload = () => {
    layOut = () => {
      if (!page.offsetWidth) return; // hidden while editing on a phone, so it has no sizes yet
      layOut = null;
      page.contentDocument.querySelector("style").remove(); // WAITING
      showPages(page.contentDocument);
      page.contentWindow.scrollTo(0, scroll);
    };
    layOut();
  };
  // Links open in a new tab instead of replacing the preview.
  page.srcdoc = result.html.replace("<head>", `<head><base target="_blank">${WAITING}`);
  page.hidden = false;
}

function fill(select, options, value) {
  select.replaceChildren(...options.map(([v, label]) => new Option(label, v)));
  select.value = value;
}

// ---- Saving and opening ----

function fileName(extension) {
  return `resume${built?.version ? `-${built.version}` : ""}.${extension}`;
}

function download(name, text, type) {
  const link = document.createElement("a");
  link.href = URL.createObjectURL(new Blob([text], { type }));
  link.download = name;
  link.click();
  setTimeout(() => URL.revokeObjectURL(link.href), 10000);
}

$("save-source").onclick = () => {
  const css = !editors.css.hidden;
  if (css) download("resume.css", editors.css.value, "text/css");
  else download("resume.md", editors.markdown.value, "text/markdown");
};
$("save-html").onclick = () => download(fileName("html"), built.html, "text/html");
$("save-pdf").onclick = () => {
  // Browsers suggest the page title as the PDF's file name.
  document.title = page.contentDocument.title;
  page.contentWindow.focus();
  page.contentWindow.print();
  setTimeout(() => { document.title = APP_TITLE; }, 1000);
};

$("open").onclick = () => $("file").click();
$("file").onchange = async () => {
  const files = [...$("file").files];
  $("file").value = ""; // so the same file can be opened again
  for (const file of files) {
    const kind = file.name.toLowerCase().endsWith(".css") ? "css" : "markdown";
    const label = kind === "css" ? "style" : "resume";
    if (editors[kind].value.trim() && !confirm(`Replace the ${label} in the editor with ${file.name}?`)) continue;
    setText(kind, await file.text());
    edit(kind);
  }
  build();
};

$("reset").onclick = async () => {
  if (!confirm("Replace your resume and style with the sample? This cannot be undone.")) return;
  try {
    const [markdown, css] = await Promise.all([sample("md"), sample("css")]);
    setText("markdown", markdown);
    setText("css", css);
    setTheme("");
    $("theme").value = $("version").value = "";
    build();
  } catch (error) {
    showError(`The sample could not be loaded (${error.message}).`);
  }
};

// ---- Controls ----

function setText(kind, text) {
  editors[kind].value = text;
  remember(kind, text);
}

function setTheme(name) {
  theme = name;
  remember("theme", name);
}

function press(buttons, chosen) {
  for (const button of buttons) button.setAttribute("aria-pressed", String(button === chosen));
}

function edit(kind) {
  for (const [name, editor] of Object.entries(editors)) editor.hidden = name !== kind;
  press(document.querySelectorAll("[data-file]"), document.querySelector(`[data-file="${kind}"]`));
  $("save-source").textContent = kind === "css" ? "Save CSS" : "Save Markdown";
}

for (const button of document.querySelectorAll("[data-file]")) {
  button.onclick = () => edit(button.dataset.file);
}
for (const button of document.querySelectorAll("[data-show]")) {
  button.onclick = () => {
    document.body.dataset.view = button.dataset.show;
    press(document.querySelectorAll("[data-show]"), button);
  };
}
for (const [kind, editor] of Object.entries(editors)) {
  editor.oninput = () => {
    remember(kind, editor.value);
    buildSoon();
  };
}
$("theme").onchange = () => {
  setTheme($("theme").value);
  build();
};
$("version").onchange = build;

new ResizeObserver(([{ contentRect: { width, height } }]) => {
  if (!width) return;
  const scale = Math.min(1, width / PAGE_WIDTH);
  page.style.width = `${width / scale}px`;
  page.style.height = `${height / scale}px`;
  page.style.transform = `scale(${scale})`;
  layOut?.();
}).observe($("preview"));

// ---- Start ----

try {
  for (const [kind, extension] of [["markdown", "md"], ["css", "css"]]) {
    editors[kind].value = recall(kind) ?? await sample(extension);
  }
  build();
} catch (error) {
  fail(error.message);
}
