"""Public archive page for Electric Eye newsletters."""


def render_archive_page():
    """Render a page populated from the published archive index."""
    return """<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Newsletter Archives | Electric Eye</title>
  <meta name="description"
        content="Browse all Electric Eye weekly, monthly and yearly newsletters.">
  <style>
    * { box-sizing: border-box; }
    body {
      margin: 0;
      background: #111114;
      color: #eee;
      font: 16px/1.6 Arial, sans-serif;
    }
    main {
      max-width: 920px;
      margin: 0 auto;
      padding: 48px 24px 80px;
    }
    h1 { font-size: 2rem; margin-bottom: 8px; }
    .edition-group {
      margin: 16px 0;
      border: 1px solid #444;
      border-radius: 6px;
      background: #19191d;
    }
    .edition-group summary {
      cursor: pointer;
      padding: 16px 20px;
      font-size: 1.2rem;
      font-weight: bold;
    }
    .edition-group summary:hover { color: #e33232; }
    .edition-group summary:focus-visible {
      outline: 2px solid #e33232;
      outline-offset: 3px;
    }
    .edition-group[open] summary { border-bottom: 1px solid #444; }
    .edition-count {
      margin-left: 10px;
      color: #aaa;
      font-size: .85rem;
      font-weight: normal;
      white-space: nowrap;
    }
    a { color: #eee; }
    a:hover { color: #e33232; }
    .home { color: #e33232; text-decoration: none; }
    ul { list-style: none; margin: 0; padding: 0 20px; }
    li { padding: 10px 0; border-bottom: 1px solid #292929; }
    li:last-child { border-bottom: 0; }
    .empty { color: #aaa; }
  </style>
</head>
<body>
  <main>
    <p><a class="home" href="https://www.electriceyerock.com/">
      ELECTRIC EYE
    </a></p>
    <h1>Newsletter Archives</h1>
    <p>Browse previous weekly, monthly and yearly editions.</p>

    <details class="edition-group">
      <summary>Weekly Editions <span class="edition-count" id="weekly-count"></span></summary>
      <ul id="weekly"><li class="empty">Loading…</li></ul>
    </details>

    <details class="edition-group">
      <summary>Monthly Editions <span class="edition-count" id="monthly-count"></span></summary>
      <ul id="monthly"><li class="empty">Loading…</li></ul>
    </details>
    <details class="edition-group">
      <summary>Yearly Editions <span class="edition-count" id="yearly-count"></span></summary>
      <ul id="yearly"><li class="empty">Loading…</li></ul>
    </details>
  </main>

  <script>
    (async function () {
      "use strict";

      try {
        const response = await fetch("./index.json", {
          cache: "no-cache"
        });
        if (!response.ok) throw new Error("Archive unavailable");

        const archive = await response.json();

        for (const frequency of ["weekly", "monthly", "yearly"]) {
          const list = document.getElementById(frequency);
          const count = document.getElementById(frequency + "-count");
          const expected = frequency === "weekly"
            ? /^weekly\\/\\d{4}-W\\d{2}\\.html$/
            : frequency === "monthly" ? /^monthly\\/\\d{4}-\\d{2}\\.html$/ : /^yearly\\/\\d{4}\\.html$/;
          const entries = (archive.editions[frequency] || []).filter(
            entry => expected.test(entry.path)
          );
          count.textContent = "(" + entries.length + ")";
          list.replaceChildren();

          if (!entries.length) {
            const empty = document.createElement("li");
            empty.className = "empty";
            empty.textContent = "No editions published yet.";
            list.appendChild(empty);
            continue;
          }

          for (const entry of entries) {
            const li = document.createElement("li");
            const link = document.createElement("a");
            link.href = new URL("../" + entry.path, location.href);
            link.textContent = entry.label;
            li.appendChild(link);
            list.appendChild(li);
          }
        }
      } catch (error) {
        for (const frequency of ["weekly", "monthly", "yearly"]) {
          document.getElementById(frequency + "-count").textContent = "(Unavailable)";
          const list = document.getElementById(frequency);
          const empty = document.createElement("li");
          empty.className = "empty";
          empty.textContent = "The archive is temporarily unavailable.";
          list.replaceChildren(empty);
        }
      }
    }());
  </script>
</body>
</html>
"""


if __name__ == "__main__":
    print(render_archive_page())
