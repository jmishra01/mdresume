// Shows a resume as separate sheets of paper, broken where printing breaks it.
// Used by the `--watch` preview and by the web app.
//
// Each sheet holds a copy of the resume laid out in columns the size of a page, moved
// sideways to show one of them, because browsers break columns by the same rules as pages.
// The copies are in a shadow tree: the original stays as it was, and is what gets printed.

const GAP = 24;
const UNITS = { px: 1, in: 96, cm: 96 / 2.54, mm: 96 / 25.4, q: 96 / 101.6, pt: 96 / 72, pc: 16 };
const SIZES = {
  a3: ["297mm", "420mm"], a4: ["210mm", "297mm"], a5: ["148mm", "210mm"], b4: ["250mm", "353mm"],
  b5: ["176mm", "250mm"], letter: ["8.5in", "11in"], legal: ["8.5in", "14in"], ledger: ["11in", "17in"],
};

function pixels(value) {
  const [, number, unit] = /^([\d.]+)([a-z]*)$/i.exec(value) || [];
  const size = parseFloat(number) * (unit ? UNITS[unit.toLowerCase()] : 1);
  return Number.isFinite(size) ? size : null;
}

// Return the paper size and margins that the @page rules set, in pixels.
function paper(css) {
  const page = { width: pixels("210mm"), height: pixels("297mm"), top: 0, right: 0, bottom: 0, left: 0 };
  for (const [, body] of css.matchAll(/@page\s*\{([^{}]*)/gi)) {
    for (const declaration of body.split(";")) {
      const [name, value = ""] = declaration.toLowerCase().replace("!important", "").split(":").map((s) => s.trim());
      const words = value.split(/\s+/);
      if (name === "size") {
        const named = SIZES[words.find((word) => word in SIZES)];
        const lengths = (named || words).map(pixels).filter((length) => length);
        if (lengths.length) [page.width, page.height = page.width] = [lengths[0], lengths[1] ?? lengths[0]];
        const [short, long] = [page.width, page.height].sort((a, b) => a - b);
        if (words.includes("landscape")) [page.width, page.height] = [long, short];
        if (words.includes("portrait")) [page.width, page.height] = [short, long];
      } else if (name === "margin") {
        const [top, right = top, bottom = top, left = right] = words.map(pixels);
        for (const [side, length] of Object.entries({ top, right, bottom, left })) page[side] = length ?? page[side];
      } else if (name.startsWith("margin-") && name.slice(7) in page) {
        page[name.slice(7)] = pixels(value) ?? page[name.slice(7)];
      }
    }
  }
  return page;
}

// Make styles for print apply on the screen, and leave out those for the screen.
function printStyles(css) {
  const swap = { print: "screen", screen: "print" };
  return css
    .replace(/@media[^{;]*/gi, (query) => query.replace(/\b(print|screen)\b/gi, (word) => swap[word.toLowerCase()]))
    .replace(/:root\b/gi, "html");
}

const hits = (a, b) => a.right > b.left + 1 && a.left < b.right - 1 && a.bottom > b.top && a.top < b.bottom;

/**
 * Show the resume in `doc` as sheets. Returns a function that lays them out again,
 * to call when the window changes size. Browsers that cannot break the resume into
 * pages keep the usual view.
 */
export function showPages(doc) {
  const resume = doc.querySelector(".resume");
  if (!resume) return () => {};
  const css = [...doc.querySelectorAll("style")].map((style) => style.textContent.replace(/\/\*[\s\S]*?\*\//g, ""));
  const page = paper(css.join("\n"));
  // Chrome rounds the printed area up to whole pixels, and a fraction of one can move a line
  // to another page. The small number is for the errors of decimal arithmetic.
  const width = Math.ceil(page.width - page.left - page.right - 0.001);
  const height = Math.ceil(page.height - page.top - page.bottom - 0.001);
  if (width <= 0 || height <= 0) return () => {};
  const step = width + page.left + page.right; // one column and the gap after it

  const make = (name, style = "") => {
    const element = doc.createElement(name);
    element.style.cssText = style;
    return element;
  };
  const host = make("div");
  host.dataset.pages = "";
  const root = host.attachShadow({ mode: "open" });
  for (const text of css) root.append(Object.assign(make("style"), { textContent: printStyles(text) }));
  // Real html and body elements, so that rules for them apply to the copies.
  const html = make("html", "display: block; background: none");
  const body = make("body", "display: block; margin: 0; padding: 0; transform-origin: 0 0");
  for (const { name, value } of doc.body.attributes) if (name !== "style") body.setAttribute(name, value);
  html.append(body);
  root.append(html);

  const hide = make("style");
  hide.textContent = "@media screen { .resume { display: none !important; } } @media print { [data-pages] { display: none !important; } }";
  doc.head.append(hide);
  resume.after(host);
  const color = doc.defaultView.getComputedStyle(body).backgroundColor;
  body.style.background = "none";

  function sheet(index) {
    const element = make("div", `position: relative; overflow: hidden; width: ${page.width}px; height: ${page.height}px;` +
      `margin: 0 0 ${GAP}px; box-shadow: 0 1px 6px rgb(0 0 0 / .18);` +
      `background: ${/^(transparent|rgba\(.*, 0\))$/.test(color) ? "#fff" : color}`);
    const flow = make("div", `position: absolute; top: ${page.top}px; left: ${page.left - index * step}px;` +
      `width: ${width}px; height: ${height}px; columns: ${width}px 1; column-fill: auto; column-gap: ${page.left + page.right}px`);
    flow.append(resume.cloneNode(true));
    element.append(flow);
    element.dataset.sheet = index + 1;
    body.append(element);
    return { element, flow };
  }

  function layout() {
    body.style.transform = "";
    body.replaceChildren();
    const first = sheet(0);
    const area = first.flow.getBoundingClientRect();
    const boxes = [...first.flow.querySelectorAll("h1, h2, h3, h4, p, li, td")].flatMap((e) => [...e.getClientRects()]);
    // Text below the page means that this browser cannot break the layout.
    if (boxes.some((box) => box.bottom > area.bottom + 2)) {
      host.remove();
      hide.remove();
      return;
    }
    const end = Math.max(area.left, ...boxes.filter((box) => box.width && box.height).map((box) => box.left));
    const count = Math.floor((end - area.left + 1) / step) + 1;
    const sheets = [first];
    for (let index = 1; index < count; index++) sheets.push(sheet(index));
    // Hide what belongs to other sheets, so that searching the page finds each word once.
    for (const { element, flow } of sheets) {
      const visible = element.getBoundingClientRect();
      const outside = [...flow.querySelectorAll("*")].filter((e) => {
        const rects = [...e.getClientRects()];
        return rects.length && !rects.some((rect) => hits(rect, visible));
      });
      for (const e of outside) e.style.visibility = "hidden";
    }

    const room = doc.documentElement.clientWidth;
    const scale = Math.min(1, room / (page.width + 2 * GAP));
    host.style.cssText = `display: block; overflow: hidden; height: ${(count * (page.height + GAP) + GAP) * scale}px`;
    body.style.width = `${page.width}px`;
    body.style.transform = `translate(${Math.max(0, (room - page.width * scale) / 2)}px, ${GAP * scale}px) scale(${scale})`;
  }

  layout();
  // Fonts and images that arrive late can move the text.
  const images = [...root.querySelectorAll("img")].map((image) => image.decode().catch(() => {}));
  if (images.length || doc.fonts.status === "loading") {
    Promise.all([doc.fonts.ready, ...images]).then(() => host.isConnected && layout());
  }
  return () => host.isConnected && layout();
}
