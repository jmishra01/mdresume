// Added to the live preview only. Reloads the page after each build, and marks
// where the pages of the PDF begin.
(() => {
  const VERSION = "{{version}}";
  let pages = [];

  // The preview and the PDF differ in spacing and letter case, and the theme adds "·".
  const squash = (text) => text.normalize("NFKC").replace(/[\s·]+/g, "").toLowerCase();

  // Return the text of an element, with the place in the page that each letter comes from.
  function read(root, skip) {
    const letters = [], places = [];
    const walker = document.createTreeWalker(root, NodeFilter.SHOW_TEXT);
    for (let node; (node = walker.nextNode()); ) {
      if (skip && skip.contains(node)) continue;
      for (let i = 0; i < node.data.length; i++) {
        for (const letter of squash(node.data[i])) {
          letters.push(letter);
          places.push([node, i]);
        }
      }
    }
    return { text: letters.join(""), places };
  }

  // On each PDF page the sidebar's text follows the main column's. Leave it out.
  function withoutSidebar(texts, sidebar) {
    let used = 0;
    return texts.map((text) => {
      const start = sidebar.slice(used, used + 15);
      const at = start ? text.lastIndexOf(start) : -1;
      if (at < 0) return text;
      used += text.length - at;
      return text.slice(0, at);
    });
  }

  // Return the place where each page after the first begins, or null if it is not found.
  function pageStarts(main, texts) {
    let expected = 0, after = 0;
    return texts.map((text, page) => {
      const target = expected;
      expected += text.length;
      if (!page || !text) return null;
      for (const length of [80, 40, 20, 10]) {
        const start = text.slice(0, length);
        // The same words can appear more than once, so take the nearest to where the page should begin.
        let best = -1;
        for (let at = main.text.indexOf(start, after); at >= 0; at = main.text.indexOf(start, at + 1)) {
          if (best < 0 || Math.abs(at - target) < Math.abs(best - target)) best = at;
        }
        if (best >= 0) {
          after = best + 1;
          return main.places[best];
        }
      }
      return null;
    }).slice(1);
  }

  function draw() {
    document.querySelectorAll("[data-mdresume]").forEach((mark) => mark.remove());
    const resume = document.querySelector(".resume");
    if (!pages.length || !resume) return;
    const add = (text, style) => {
      const mark = document.createElement("div");
      mark.dataset.mdresume = "";
      mark.textContent = text;
      mark.style.cssText = "all: initial; box-sizing: border-box; pointer-events: none; z-index: 9;" +
        "font: 11px/1.4 system-ui, sans-serif; color: #b42318;" + style;
      document.documentElement.append(mark);
    };
    add(pages.length === 1 ? "1 page" : `${pages.length} pages`,
      "position: fixed; top: 8px; right: 8px; padding: 2px 8px; border-radius: 9px; background: #fff; border: 1px solid #b42318;");

    const sidebar = resume.querySelector(".sidebar");
    const main = read(resume, sidebar);
    let texts = pages.map(squash);
    if (sidebar) texts = withoutSidebar(texts, read(sidebar).text);
    const paper = resume.getBoundingClientRect();
    let { left, right } = paper, side = "right";
    if (sidebar) { // only the main column breaks here
      const column = resume.querySelector(".main-column").getBoundingClientRect();
      if (column.left < sidebar.getBoundingClientRect().left) {
        right = column.right;
        side = "left";
      } else {
        left = column.left;
      }
    }
    // The label goes in the paper's margin, which narrow windows do not have.
    const roomy = parseFloat(getComputedStyle(resume).paddingLeft) > 44;
    pageStarts(main, texts).forEach((place, index) => {
      if (!place) return;
      const range = document.createRange();
      range.setStart(place[0], place[1]);
      range.setEnd(place[0], place[1] + 1);
      const top = range.getBoundingClientRect().top + scrollY;
      add(roomy ? `Page ${index + 2}` : "", `position: absolute; top: ${top - 1}px; left: ${left + scrollX}px;` +
        `width: ${right - left}px; padding: 0 4px; text-align: ${side}; border-top: 1px dashed #b42318;`);
    });
  }

  const events = new EventSource("{{events}}");
  events.onmessage = (event) => {
    if (event.data !== VERSION) location.reload();
  };
  events.addEventListener("pages", (event) => {
    const built = JSON.parse(event.data);
    if (built.version !== VERSION) return;
    pages = built.pages;
    draw();
  });
  addEventListener("resize", draw);
  addEventListener("load", draw); // images and fonts can move the text
  addEventListener("beforeprint", () => document.querySelectorAll("[data-mdresume]").forEach((mark) => mark.remove()));
  addEventListener("afterprint", draw);
})();
