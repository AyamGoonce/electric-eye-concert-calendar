const assert = require("node:assert/strict");
const fs = require("node:fs");
const test = require("node:test");
const vm = require("node:vm");

class Element {
  constructor(tagName, options = {}) {
    this.tagName = tagName.toLowerCase();
    this.classes = new Set(options.classes || []);
    this.attributes = options.attributes || {};
    this.parentElement = options.parent || null;
    this.children = [];
    this.dataset = {};
    this.className = "";
    this.href = "";
    this.textContent = "";
  }

  closest(selectorList) {
    for (let element = this; element; element = element.parentElement) {
      if (selectorList.split(",").some((selector) => element.matches(selector.trim()))) return element;
    }
    return null;
  }

  matches(selector) {
    if (!selector) return false;
    if (selector.startsWith(".")) return this.classes.has(selector.slice(1)) || this.className.split(/\s+/).includes(selector.slice(1));
    const attribute = selector.match(/^\[([^=\]]+)(?:=['"]?([^'"\]]+)['"]?)?\]$/);
    if (attribute) {
      if (!(attribute[1] in this.attributes)) return false;
      return attribute[2] === undefined || this.attributes[attribute[1]] === attribute[2];
    }
    return this.tagName === selector.toLowerCase();
  }

  append(node) {
    node.parentElement = this;
    this.children.push(node);
  }

  insertBefore(node, other) {
    node.parentElement = this;
    this.children.splice(this.children.indexOf(other), 0, node);
  }

  remove() {
    if (this.parentElement) {
      this.parentElement.children = this.parentElement.children.filter(node => node !== this);
      this.parentElement = null;
    }
  }

  setAttribute(name, value) { this.attributes[name] = value; }

  querySelector(selector) {
    for (const child of this.children) {
      if (child.matches(selector)) return child;
      const nested = child.querySelector(selector);
      if (nested) return nested;
    }
    return null;
  }
}

class TextNode {
  constructor(value, parentElement) {
    this.nodeValue = value;
    this.parentElement = parentElement;
    this.replacement = null;
  }

  replaceWith(fragment) {
    this.replacement = fragment.children;
  }
}

function linkedText(node) {
  return (node.replacement || []).filter((item) => item instanceof Element && item.tagName === "a");
}

test("Blogger Blog widget article is linked while sidebar and protected content are untouched", () => {
  const blogWidget = new Element("div", {classes: ["widget", "Blog"]});
  const postBody = new Element("div", {classes: ["post-body"], parent: blogWidget});
  const paragraph = new Element("p", {parent: postBody});
  const articleText = new TextNode("Sparks played in Paris.", paragraph);
  const secondParagraph = new Element("p", {parent: postBody});
  const secondOccurrence = new TextNode("Sparks returned for an encore.", secondParagraph);
  const ordinaryProse = new TextNode("The lights went down before the show.", secondParagraph);
  const aliasProse = new TextNode("Sheepdogs closed the festival.", secondParagraph);
  const curlyArtist = new TextNode("Keb’ Mo’ announced a new recording.", secondParagraph);
  const straightArtist = new TextNode("Keb' Mo' played another show.", secondParagraph);

  const existingAnchor = new Element("a", {parent: postBody});
  const anchorText = new TextNode("Sparks existing link", existingAnchor);
  const ad = new Element("ins", {classes: ["adsbygoogle"], parent: postBody});
  const adText = new TextNode("Sparks advertisement", ad);
  const embed = new Element("iframe", {parent: postBody});
  const embedText = new TextNode("Sparks embed", embed);
  const optOut = new Element("p", {attributes: {"data-ee-no-autolink": ""}, parent: postBody});
  const optOutText = new TextNode("Sparks opted out", optOut);

  postBody.textNodes = [articleText, secondOccurrence, ordinaryProse, aliasProse, curlyArtist, straightArtist, anchorText, adText, embedText, optOutText];

  const sidebarWidget = new Element("aside", {classes: ["widget"]});
  const sidebarText = new TextNode("Sparks sidebar item", sidebarWidget);
  sidebarWidget.textNodes = [sidebarText];

  const document = {
    documentElement: {dataset: {}},
    readyState: "complete",
    querySelectorAll(selector) {
      assert.equal(selector, ".post-body, .entry-content");
      return [postBody];
    },
    createTreeWalker(root) {
      let index = 0;
      return {nextNode: () => root.textNodes[index++] || null};
    },
    createDocumentFragment() {
      return {children: [], append(node) { this.children.push(node); }};
    },
    createTextNode(value) {
      return new TextNode(value, null);
    },
    createElement(tagName) {
      return new Element(tagName);
    },
    addEventListener() {},
  };
  const window = {
    ElectricEyeArtistLookup: {
      artistPage: "https://example.test/artist.html?artist=",
      proseAutolinkExclusions: ["down"],
      terms: {Sparks: "sparks", Down: "down", Sheepdogs: "the-sheepdogs", "Keb\u0027 Mo\u0027": "keb-mo"},
    },
  };
  const source = fs.readFileSync("concert_calendar/static/artist-autolinker.js", "utf8");

  vm.runInNewContext(source, {window, document, NodeFilter: {SHOW_TEXT: 4}, Set, Object, RegExp, encodeURIComponent});

  const links = linkedText(articleText);
  assert.equal(links.length, 1);
  assert.equal(links[0].textContent, "Sparks");
  assert.equal(links[0].href, "https://example.test/artist.html?artist=sparks/");
  assert.equal(linkedText(secondOccurrence).length, 0, "only the first occurrence is linked by default");
  assert.equal(linkedText(ordinaryProse).length, 0, "ordinary down prose is not linked to Down");
  assert.equal(linkedText(aliasProse)[0].href, "https://example.test/artist.html?artist=the-sheepdogs/");
  const curlyLinks = linkedText(curlyArtist);
  assert.equal(curlyLinks.length, 1, "typographic apostrophes match the canonical artist");
  assert.equal(curlyLinks[0].textContent, "Keb’ Mo’", "the article's original typography is preserved");
  assert.equal(curlyLinks[0].href, "https://example.test/artist.html?artist=keb-mo/");
  assert.equal(linkedText(straightArtist).length, 0, "straight and curly variants count as one artist");
  assert.equal(anchorText.replacement, null, "existing anchor is untouched");
  assert.equal(adText.replacement, null, "ad is untouched");
  assert.equal(embedText.replacement, null, "embed is untouched");
  assert.equal(optOutText.replacement, null, "explicit opt-out is untouched");
  assert.equal(sidebarText.replacement, null, "sidebar widget outside the article root is untouched");
});


test("ambiguous Hicham links only in the reviewed Dendana article", () => {
  const review = "/2026/12/dendana-babour-sauvage-paris-december.html";
  const source = fs.readFileSync("concert_calendar/static/artist-autolinker.js", "utf8");
  for (const pathname of [review, "/other-article.html"]) {
    const root = new Element("div", {classes: ["post-body"]});
    const text = new TextNode("Hicham and Ryadh played the show.", root);
    const document = {
      documentElement: {dataset: {}}, readyState: "complete",
      querySelectorAll: () => [root],
      createTreeWalker() { let done = false; return {nextNode() { if (done) return null; done = true; return text; }}; },
      createDocumentFragment() { return {children: [], append(node) { this.children.push(node); }}; },
      createTextNode: value => new TextNode(value, null),
      createElement: tag => new Element(tag), addEventListener() {},
    };
    const window = {
      location: {pathname},
      ElectricEyeArtistLookup: {
        artistPage: "/artist/", proseAutolinkExclusions: ["hicham"],
        proseAutolinkArticleAllowlist: {[review]: ["hicham"]},
        terms: {Hicham: "hicham", Ryadh: "ryadh"},
      },
    };
    vm.runInNewContext(source, {window, document, NodeFilter: {SHOW_TEXT: 4}, Set, Object, RegExp, encodeURIComponent});
    assert.deepEqual(linkedText(text).map(link => link.href),
      pathname === review ? ["/artist/hicham/", "/artist/ryadh/"] : ["/artist/ryadh/"]);
  }
});

test("artist page waits for delayed concert feed and renders concert once", () => {
  const handlers = {};
  const mount = new Element("main");
  mount.dataset = {};
  const document = {
    getElementById: () => mount,
    createElement: tag => new Element(tag),
    addEventListener: (name, fn) => { handlers[name] = fn; }
  };
  const window = {
    ElectricEyeContentIndex: {artists: {"floor-jansen": {n: "Floor Jansen", ar: ["news"]}}, articles: {news: {y: "news", d: "2026-10-15", t: "News article", u: "/news"}}},
    ElectricEyeGenreData: {genres: []}
  };
  const source = fs.readFileSync("concert_calendar/static/artist-page.js", "utf8");
  vm.runInNewContext(source, {
    window, document, URLSearchParams, location: {search: "", pathname: "/artist/floor-jansen/"},
    fetch: async () => ({ok: false})
  });
  assert.equal(mount.dataset.ready, undefined);
  window.ElectricEyeConcertData = [{h: "Floor Jansen", d: "2027-01-15", v: "Bataclan", i: "example"}];
  handlers["ee:concert-data-ready"]();
  handlers["DOMContentLoaded"]();
  const sections = mount.children.filter(node => node.tagName === "section");
  assert.deepEqual(sections.map(section => section.children[0].textContent), ["Upcoming Concerts", "News"]);
  assert.match(sections[0].children[1].children[0].children[0].textContent, /Bataclan/);
});


test("artist page displays available news and concert thumbnails without placeholders", () => {
  const mount = new Element("main");
  mount.dataset = {};
  const document = {getElementById: () => mount, createElement: tag => new Element(tag), addEventListener() {}};
  const window = {
    ElectricEyeContentIndex: {artists: {"floor-jansen": {n: "Floor Jansen", ar: ["news", "other"]}}, articles: {
      news: {y: "news", d: "2026-10-15", t: "News", u: "/news", im: "https://example.test/news.jpg"},
      other: {y: "news", d: "2026-10-14", t: "Other", u: "/other"}
    }},
    ElectricEyeGenreData: {genres: []},
    ElectricEyeConcertData: [{h: "Floor Jansen", d: "2027-01-15", v: "Bataclan", i: "example", im: "https://example.test/concert.jpg"}]
  };
  vm.runInNewContext(fs.readFileSync("concert_calendar/static/artist-page.js", "utf8"), {
    window, document, URL, URLSearchParams, location: {search: "", pathname: "/artist/floor-jansen/"},
    fetch: async () => ({ok: false})
  });
  const sections = mount.children.filter(node => node.tagName === "section");
  const news = sections.find(section => section.children[0].textContent === "News").children[1].children;
  const concert = sections.find(section => section.children[0].textContent === "Upcoming Concerts").children[1].children[0];
  assert.equal(news[0].children[0].querySelector("img").src, "https://example.test/news.jpg");
  assert.equal(news[0].children[0].querySelector("img").loading, "lazy");
  assert.equal(news[1].children[0].tagName, "div");
  assert.equal(concert.children[0].querySelector("img").src, "https://example.test/concert.jpg");
  assert.match(concert.children[1].href, /#event-example$/);
});

test("single-article shortcuts fall back to artist pages only on the current article", () => {
  const jawhar = "https://www.electriceyerock.com/2025/11/jawhar-palais-de-la-porte-doree-paris.html";
  const ladyboys = "https://www.electriceyerock.com/2026/12/the-ladyboys-la-dame-de-canton-paris.html";
  const source = fs.readFileSync("concert_calendar/static/artist-autolinker.js", "utf8");
  for (const [href, expected] of [
    [jawhar, ["/artist/jawhar/", ladyboys]],
    [jawhar + "?m=1#comments", ["/artist/jawhar/", ladyboys]],
    [jawhar.replace("www.", ""), ["/artist/jawhar/", ladyboys]],
    [ladyboys, [jawhar, "/artist/the-ladyboys/"]],
    ["https://www.electriceyerock.com/2026/12/other.html", [jawhar, ladyboys]],
  ]) {
    const root = new Element("div", {classes: ["post-body"]});
    const text = new TextNode("Jawhar, The Ladyboys, Sparks, Down, jawhar.", root);
    const lowerCase = new TextNode("jawhar", root);
    const nodes = [lowerCase, text];
    const document = {
      documentElement: {dataset: {}}, readyState: "complete",
      querySelectorAll: () => [root],
      createTreeWalker() { let index = 0; return {nextNode: () => nodes[index++] || null}; },
      createDocumentFragment() { return {children: [], append(node) { this.children.push(node); }}; },
      createTextNode: value => new TextNode(value, null),
      createElement: tag => new Element(tag), addEventListener() {},
    };
    const window = {
      location: new URL(href),
      ElectricEyeArtistLookup: {
        artistPage: "/artist/", proseAutolinkExclusions: ["down"],
        terms: {Jawhar: "jawhar", "The Ladyboys": "the-ladyboys", Sparks: "sparks", Down: "down"},
        directArticleUrls: {jawhar, "the-ladyboys": ladyboys},
      },
    };
    vm.runInNewContext(source, {window, document, NodeFilter: {SHOW_TEXT: 4}, Set, Object, RegExp, URL, encodeURIComponent});
    assert.deepEqual(linkedText(text).map(link => link.href), [...expected, "/artist/sparks/"], href);
    assert.equal(linkedText(lowerCase).length, 0, "lowercase single-word safeguard is preserved");
  }
});

