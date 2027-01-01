(function () {
  "use strict";

  var calendarUrl =
    "https://www.electriceyerock.com/p/paris-area-concert-calendar.html";

  var headings = {
    concert_review: "Concert Reviews",
    interview: "Interviews",
    album_review: "Album Reviews",
    news: "News",
    playlist: "Playlists",
    other: "More from Electric Eye"
  };

  function text(parent, tag, value, cls) {
    var node = document.createElement(tag);
    node.textContent = value;
    if (cls) node.className = cls;
    parent.append(node);
    return node;
  }

  function safeImage(value) {
    try {
      var url = new URL(value);
      return url.protocol === "https:" && !url.username && !url.password ? url : null;
    } catch (_) { return null; }
  }

  var externalLinkFeed = "https://raw.githubusercontent.com/AyamGoonce/electric-eye-concert-calendar/artist-links-public/artist-links.json";
  var externalPlatforms = {website:"Official website", facebook:"Facebook", instagram:"Instagram", appleMusic:"Apple Music", youtube:"YouTube"};

  function safeProfile(platform, value) {
    if (typeof value !== "string" || value.length > 400 || /[\\\s]/.test(value)) return null;
    var u = safeImage(value);
    if (!u || u.port || u.search || u.hash) return null;
    var host = u.hostname, path = u.pathname.replace(/\/$/, "");
    var blocked = /(?:^|\.)(facebook\.com|instagram\.com|youtube\.com|youtu\.be|apple\.com|wikidata\.org|wikipedia\.org|musicbrainz\.org|linktr\.ee|spotify\.com)$/;
    if (platform === "website") return !blocked.test(host) && /\.[a-z]{2,63}$/.test(host) ? u : null;
    if (platform === "appleMusic") return host === "music.apple.com" && /^\/(?:[a-z]{2}\/)?artist\/(?:[^/]+\/)?[1-9][0-9]{0,19}$/.test(path) ? u : null;
    if (platform === "youtube") return /^(www\.)?youtube\.com$/.test(host) && /^\/(?:@[A-Za-z0-9_.-]{1,100}|channel\/UC[A-Za-z0-9_-]{22}|(?:user|c)\/[A-Za-z0-9_.-]{1,100})$/.test(path) ? u : null;
    if (platform === "facebook" || platform === "instagram") {
      var domain = platform + ".com", name = path.slice(1).toLowerCase();
      return (host === domain || host === "www." + domain) && /^\/[A-Za-z0-9_.-]{1,100}$/.test(path) &&
        !/^(share|sharer|search|watch|videos|reels?|p|explore|accounts|login|about|posts|events|groups|pages|redirect|intent|channel|user|c)$/.test(name) ? u : null;
    }
    return null;
  }

  function renderExternalLinks(title, artist, slug) {
    if (!artist || !/^[a-z0-9]+(?:-[a-z0-9]+)*$/.test(slug)) return;
    var links = {}, row;
    var identity = artist.identity || {};
    var aid = identity.appleIdentityConfidence === "HIGH" && /^[1-9][0-9]{0,19}$/.test(String(identity.appleArtistId)) ? String(identity.appleArtistId) : "";
    if (artist.os) links.website = artist.os;
    if (aid) links.appleMusic = "https://music.apple.com/artist/" + aid;
    function draw() {
      var fresh = document.createElement("span");
      fresh.className = "ee-artist-external";
      Object.keys(externalPlatforms).forEach(function (platform) {
        var url = safeProfile(platform, links[platform]);
        if (!url) return;
        var link = document.createElement("a");
        link.className = "ee-external-icon ee-external-" + platform;
        // Match the existing Electric Eye Apple affiliate settings. Keep the
        // registry canonical; add tracking only after validating the destination.
        if (platform === "appleMusic") {
          url.searchParams.set("at", "1010lScn");
          url.searchParams.set("app", "music");
          url.searchParams.set("ct", "ee-artist-index");
          url.searchParams.set("ls", "1");
        }
        link.href = url.href;
        link.target = "_blank";
        link.rel = "noopener noreferrer";
        link.title = externalPlatforms[platform];
        link.setAttribute("aria-label", externalPlatforms[platform] + " — " + artist.n);
        fresh.append(link);
      });
      if (row) row.remove();
      row = fresh;
      title.append(row);
    }
    draw();
    if (typeof fetch !== "function" || typeof AbortController !== "function") return;
    var controller = new AbortController();
    var timeout = setTimeout(function () { controller.abort(); }, 6000);
    fetch(externalLinkFeed, {signal:controller.signal, cache:"no-cache"}).then(function (response) {
      if (!response.ok) throw new Error("Artist links unavailable");
      return response.json();
    }).then(function (data) {
      if (!data || data.schemaVersion !== 1 || !data.artists || !Object.prototype.hasOwnProperty.call(data.artists, slug)) return;
      var record = data.artists[slug];
      if (!record || record.name !== artist.n || !record.links) return;
      // Refuse the entire optional record if a newer reviewed Apple identity disagrees.
      if (aid && record.anchors && record.anchors.apple && record.anchors.apple !== aid) return;
      Object.keys(externalPlatforms).forEach(function (platform) {
        var item = record.links[platform];
        if (!item || !/^(verified|corroborated)$/.test(item.confidence) || !Array.isArray(item.evidence) || !item.evidence.length || !safeProfile(platform, item.url)) return;
        if (platform === "appleMusic" && aid && item.url.replace(/\/$/, "").split("/").pop() !== aid) return;
        if (!links[platform] || item.source === "Editorial review") links[platform] = item.url;
      });
      draw();
    }).catch(function () { /* Missing or stale registry never blocks artist coverage. */ })
      .finally(function () { clearTimeout(timeout); });
  }

  function thumbnail(parent, value, square) {
    var url = safeImage(value);
    if (!url) return;
    var image = document.createElement("img");
    image.src = url.href;
    image.alt = "";
    image.loading = "lazy";
    image.decoding = "async";
    image.width = 96;
    image.height = square ? 96 : 72;
    if (square) image.className = "ee-album-thumb";
    image.onerror = function () { image.remove(); };
    parent.append(image);
  }

  function humanDate(value) {
    return new Intl.DateTimeFormat("en-GB", {
      day: "numeric",
      month: "long",
      year: "numeric",
      timeZone: "UTC"
    }).format(new Date(value + "T12:00:00Z"));
  }

  function slugify(value) {
    return String(value || "")
      .normalize("NFD")
      .replace(/[\u0300-\u036f]/g, "")
      .toLocaleLowerCase()
      .replace(/['’]/g, "")
      .replace(/[^a-z0-9]+/g, "-")
      .replace(/^-+|-+$/g, "");
  }

  function eventNames(event) {
    return [event.h]
      .concat(event.ch || [])
      .concat(event.o || []);
  }

  function findGenreArtistName(slug, genreData) {
    var found = "";

    (genreData && genreData.genres || []).some(function (genre) {
      return (genre.artists || []).some(function (name) {
        if (slugify(name) === slug) {
          found = name;
          return true;
        }
        return false;
      });
    });

    return found;
  }

  function findCalendarArtistName(slug, events) {
    var found = "";

    events.some(function (event) {
      return eventNames(event).some(function (name) {
        if (slugify(name) === slug) {
          found = name;
          return true;
        }
        return false;
      });
    });

    return found;
  }

  // Forum integration uses only an already indexed artist, with no background
  // requests to ProBoards. The native search shortcut is independently opt-in.
  function renderForumSearch(mount, artist, slug) {
    var config = window.ElectricEyeForumSearch || {};
    if (!artist || !artist.n || artist.hideFromArtistIndex ||
        !/^[a-z0-9]+(?:-[a-z0-9]+)*$/.test(slug) || config.enabled !== true) return;
    var path = config.path || "/search";
    if ((path !== "/search" && path !== "/search/results") ||
        !/^[a-zA-Z][a-zA-Z0-9_]{0,40}$/.test(config.queryParam || "")) return;
    var url = new URL("https://electriceye.freeforums.net" + path);
    Object.keys(config.fixedParams || {}).forEach(function (key) {
      if (/^[a-zA-Z][a-zA-Z0-9_]{0,40}$/.test(key) && typeof config.fixedParams[key] === "string")
        url.searchParams.set(key, config.fixedParams[key]);
    });
    url.searchParams.set(config.queryParam, artist.n);
    var link = text(mount, "a", "Search Electric Eye Forum for " + artist.n);
    link.href = url.href;
  }

  function renderForumDiscussions(mount, artist, slug, remoteData) {
    if (!artist || !artist.n || artist.hideFromArtistIndex ||
        !/^[a-z0-9]+(?:-[a-z0-9]+)*$/.test(slug)) return;
    var config = window.ElectricEyeForumSearch || {};
    var data = remoteData || window.ElectricEyeForumDiscussions;
    var enabled = remoteData ? remoteData.enabled === true : config.discussionsEnabled === true;
    var rows = new Map(), now = Date.now();
    // A future approved registry must provide explicit, fresh public board
    // verification. Raw RSS candidates are never displayed here.
    if (enabled && data && data.enabled !== false && data.schemaVersion === 1 &&
        data.artists && Object.prototype.hasOwnProperty.call(data.artists, slug) &&
        Array.isArray(data.artists[slug]) && data.artists[slug].length <= 50000) {
      data.artists[slug].forEach(function (row) {
        if (!row || row.status !== "public-board-verified" || ![4,11].includes(row.boardId) ||
            typeof row.title !== "string" || !row.title.trim() || row.title.length > 500 ||
            /[\x00-\x1f\x7f]/.test(row.title) || typeof row.url !== "string") return;
        var age = now - Date.parse(row.verifiedAt);
        if (!Number.isFinite(age) || age < 0 || age > 7 * 86400000) return;
        try {
          var u = new URL(row.url);
          var m = u.pathname.match(/^\/thread\/([1-9][0-9]{0,15})(?:\/[a-z0-9-]+)?\/?$/i);
          if (u.protocol !== "https:" || u.hostname !== "electriceye.freeforums.net" ||
              u.username || u.password || u.port || u.search || u.hash || !m ||
              row.threadId !== m[1]) return;
          var destination = u.href;
          var matchRank = 0;
          if (row.matchType === "opening-post" || row.matchType === "repeated-replies") {
            if (row.postThreadId !== row.threadId || typeof row.postId !== "string" ||
                !/^[1-9][0-9]{0,15}$/.test(row.postId) ||
                row.postUrl !== "https://electriceye.freeforums.net/post/" + row.postId + "/thread") return;
            destination = row.postUrl;
            matchRank = row.matchType === "opening-post" ? 1 : 2;
          } else if (row.matchType !== undefined && row.matchType !== "title") return;
          var activity = typeof row.lastActivityAt === "string" ? Date.parse(row.lastActivityAt) : NaN;
          if (!Number.isFinite(activity) || activity > Date.parse(row.verifiedAt) || activity <= 0) activity = -1;
          var old = rows.get(m[1]);
          // Keep the most recent valid representation of a repeated thread.
          if (!old || matchRank < old.matchRank || (matchRank === old.matchRank &&
              (activity > old.activity || (activity === old.activity && age < old.age))))
            rows.set(m[1], {id:m[1],title:row.title,url:destination,activity:activity,age:age,matchRank:matchRank});
        } catch (_) { /* Ignore malformed rows. */ }
      });
    }
    var previous = typeof document.getElementById === "function" && document.getElementById("ee-forum-discussions");
    if (previous && previous.parentNode === mount) previous.remove();
    if (!rows.size) return; // No heading, space, button or placeholder.
    var discussions = Array.from(rows.values());
    if (discussions.some(function (row) { return row.matchRank === 0; }))
      discussions = discussions.filter(function (row) { return row.matchRank === 0; });
    discussions.sort(function (a,b) {
      // Unknown activity must never be confused with the verification date.
      // Prefer dated rows, then descending thread ID as a legacy fallback.
      return b.activity - a.activity || b.id.length - a.id.length ||
        b.id.localeCompare(a.id);
    });
    var section = document.createElement("section");
    section.id = "ee-forum-discussions";
    text(section, "h2", "From the Electric Eye Forum");
    var list = document.createElement("ul");
    section.append(list);
    var shown = 0, pageSize = 5;
    var more = document.createElement("button");
    more.type = "button";
    more.className = "ee-social-more";
    more.setAttribute("aria-controls", "ee-forum-discussion-list");
    list.id = "ee-forum-discussion-list";
    function appendPage() {
      discussions.slice(shown, shown + pageSize).forEach(function (row) {
        var item = document.createElement("li"), link = document.createElement("a");
        link.href = row.url;
        link.textContent = row.title;
        item.append(link);
        list.append(item);
      });
      shown = Math.min(shown + pageSize, discussions.length);
      more.textContent = "Show more discussions";
      more.hidden = shown === discussions.length;
    }
    more.addEventListener("click", appendPage);
    appendPage();
    if (discussions.length > pageSize) section.append(more);
    mount.append(section);
  }

  // Optional data from our own independent GitHub publication, never ProBoards.
  // A missing/disabled/stale asset has no effect on existing artist page content.
  function loadForumDiscussions(mount, artist, slug) {
    if (!artist || !artist.n || artist.hideFromArtistIndex || typeof window.fetch !== "function" ||
        typeof AbortController !== "function") return;
    if (mount.dataset.forumRequested) return;
    mount.dataset.forumRequested = "1";
    var controller = new AbortController();
    var timer = setTimeout(function () { controller.abort(); }, 6000);
    window.fetch("https://raw.githubusercontent.com/AyamGoonce/electric-eye-concert-calendar/forum-discussions-public/discussions.json",
                 {credentials:"omit", cache:"no-cache", signal:controller.signal})
      .then(function (response) { if (!response.ok) return null; return response.json(); })
      .then(function (data) { if (data && data.enabled === true) renderForumDiscussions(mount, artist, slug, data); })
      .catch(function () {}).finally(function () { clearTimeout(timer); });
  }

  function render() {
    var mount = document.getElementById("ee-artist-results");
    var index = window.ElectricEyeContentIndex;
    var events = window.ElectricEyeConcertData;
    var concertDataFailed = mount && mount.dataset.concertDataFailed === "1";
    var genreData = window.ElectricEyeGenreData;

    if (
      !mount ||
      !index ||
      !genreData ||
      (!Array.isArray(events) && !concertDataFailed) ||
      mount.dataset.ready
    ) {
      return;
    }

    events = Array.isArray(events) ? events : [];

    var slug =
      new URLSearchParams(location.search).get("artist") ||
      (location.pathname.match(/\/artist\/([^/]+)\/?$/) || [])[1] ||
      "";

    slug = decodeURIComponent(slug);

    var artist = index.artists[slug] || null;

    var artistName =
      (artist && artist.n) ||
      findGenreArtistName(slug, genreData) ||
      findCalendarArtistName(slug, events);

    var matchedEvents = events.filter(function (event) {
      var linkedThroughCoverage = (event.ee || []).some(function (link) {
        return link.slug === slug;
      });

      var linkedThroughBill = eventNames(event).some(function (name) {
        return slugify(name) === slug;
      });

      return linkedThroughCoverage || linkedThroughBill;
    });

    if (!artistName) {
      mount.dataset.ready = "1";
      text(
        mount,
        "p",
        "No Electric Eye artist record was found.",
        "ee-artist-empty"
      );
      return;
    }

    mount.dataset.ready = "1";

    var home=document.createElement("a");home.href="https://www.electriceyerock.com/p/welcome-to-electric-eye.html";home.textContent="Electric Eye";home.className="ee-page-kicker ee-home-link";mount.append(home);
    var title = text(mount, "h1", artistName, "ee-artist-title");
    renderExternalLinks(title, artist, slug);
    if (Object.prototype.hasOwnProperty.call(index.artists, slug)) {
      renderForumSearch(mount, artist, slug);
    }

    var articleIds = artist ? (artist.ar || []) : [];

    if (articleIds.length) {
      text(
        mount,
        "p",
        "Reviews, interviews, news and archive coverage.",
        "ee-page-context"
      );
    } else if (matchedEvents.length) {
      text(
        mount,
        "p",
        "Concert dates and Electric Eye archive connections.",
        "ee-page-context"
      );
    } else {
      text(
        mount,
        "p",
        "Electric Eye artist archive.",
        "ee-page-context"
      );
    }

    if (articleIds.length) {
      var groups = {};

      articleIds
        .map(function (id) {
          return index.articles[id];
        })
        .filter(Boolean)
        .forEach(function (article) {
          (groups[article.y] || (groups[article.y] = [])).push(article);
        });

      Object.keys(headings).forEach(function (kind) {
        if (!groups[kind]) return;

        var section = document.createElement("section");
        text(section, "h2", headings[kind]);

        var list = document.createElement("ul");

        groups[kind]
          .sort(function (a, b) {
            return b.d.localeCompare(a.d);
          })
          .forEach(function (article) {
            var item = document.createElement("li");
            item.className = "ee-article-card";

            thumbnail(item, article.im, false);

            var copy = document.createElement("div");

            var link = document.createElement("a");
            link.href = article.u;
            link.textContent = article.t;
            copy.append(link);

            var time = document.createElement("time");
            time.dateTime = article.d;
            time.textContent = humanDate(article.d);
            copy.append(time);

            item.append(copy);
            list.append(item);
          });

        section.append(list);
        mount.append(section);
      });
    }

    if (matchedEvents.length) {
      var concertSection = document.createElement("section");
      text(concertSection, "h2", "Upcoming Concerts");

      var concertList = document.createElement("ul");

      matchedEvents
        .slice()
        .sort(function (a, b) {
          return a.d.localeCompare(b.d);
        })
        .forEach(function (event) {
          var item = document.createElement("li");
          item.className = "ee-article-card";

          var link = document.createElement("a");
          thumbnail(item, event.im, false);
          link.href = calendarUrl+"#event-"+event.i;
          link.textContent =
            humanDate(event.d) +
            " — " +
            event.h +
            " — " +
            event.v;

          item.append(link);
          concertList.append(item);
        });

      concertSection.append(concertList);
      mount.append(concertSection);
    }
    if (Object.prototype.hasOwnProperty.call(index.artists, slug)) {
      renderForumDiscussions(mount, artist, slug);
      loadForumDiscussions(mount, artist, slug);
    }
  }

  // Album data is an optional, independent public feed. Never block archive rendering.
  var albumFeed = "https://raw.githubusercontent.com/AyamGoonce/electric-eye-album-releases/test-publication/preview/public/";
  var albumRequest;
  function loadAlbums() {
    if (!albumRequest) albumRequest = (async function () {
      var response = await fetch(albumFeed + "current.json", {cache: "no-cache"});
      if (!response.ok) throw new Error("Album manifest unavailable");
      var manifest = await response.json();
      if (manifest.schema_version !== 1 || !/^[a-f0-9]{64}$/.test(manifest.sha256) ||
          manifest.asset !== "releases-" + manifest.sha256 + ".json") throw new Error("Invalid album manifest");
      response = await fetch(albumFeed + manifest.asset);
      if (!response.ok) throw new Error("Album asset unavailable");
      var bytes = await response.arrayBuffer();
      var digest = Array.from(new Uint8Array(await crypto.subtle.digest("SHA-256", bytes)))
        .map(function (b) { return b.toString(16).padStart(2, "0"); }).join("");
      if (digest !== manifest.sha256) throw new Error("Album checksum mismatch");
      var payload = JSON.parse(new TextDecoder().decode(bytes));
      if (payload.schema_version !== 1 || payload.mode !== "public-test" ||
          !Array.isArray(payload.releases) || payload.count !== manifest.count ||
          payload.releases.length !== manifest.count) throw new Error("Invalid album payload");
      return payload.releases;
    }());
    return albumRequest;
  }

  function renderAlbums() {
    var mount = document.getElementById("ee-artist-results");
    if (!mount || !mount.dataset.ready || !mount.querySelector("h1") ||
        mount.dataset.albumsRequested) return;
    mount.dataset.albumsRequested = "1";
    var slug = new URLSearchParams(location.search).get("artist") ||
      (location.pathname.match(/\/artist\/([^/]+)\/?$/) || [])[1] || "";
    try { slug = decodeURIComponent(slug); } catch (_) { return; }
    loadAlbums().then(function (rows) {
      var today = new Intl.DateTimeFormat("en-CA", {timeZone:"Europe/Paris",
        year:"numeric",month:"2-digit",day:"2-digit"}).formatToParts(new Date());
      var parts = {};
      today.forEach(function (p) { parts[p.type] = p.value; });
      var cutoff = parts.year + "-" + parts.month + "-" + parts.day;
      var seen = new Set();
      var matches = rows.filter(function (row) {
        if (!row || typeof row.id !== "string" || typeof row.title !== "string" ||
            typeof row.date !== "string" || !/^\d{4}-\d{2}-\d{2}$/.test(row.date) ||
            row.date < cutoff || seen.has(row.id)) return false;
        // Use the verified Electric Eye crosswalk, not fuzzy names or ambiguous slugs.
        try {
          var url = new URL(row.artist_url);
          if (url.origin !== "https://archive.electriceyerock.com" ||
              decodeURIComponent(url.pathname.replace(/\/$/, "")) !== "/artist/" + slug) return false;
        } catch (_) { return false; }
        seen.add(row.id);
        return true;
      }).sort(function (a,b) { return a.date.localeCompare(b.date) || a.title.localeCompare(b.title); });
      if (!matches.length) return;
      var section = document.createElement("section");
      text(section, "h2", "Upcoming Albums");
      var list = document.createElement("ul");
      matches.forEach(function (row) {
        var item = document.createElement("li");
        item.className = "ee-article-card";
        var art = safeImage(row.artwork_url);
        var apple = safeImage(row.album_url);
        // Apple-sourced artwork requires the promotional link and badge.
        if (art && apple && art.hostname.endsWith(".mzstatic.com") &&
            apple.hostname === "music.apple.com" && /^\/fr\/album\//.test(apple.pathname) &&
            row.artwork_usage === "apple_promotional_badge_required") {
          var artLink = document.createElement("a");
          artLink.href = apple.href;
          artLink.className = "ee-album-art-link";
          artLink.setAttribute("aria-label", "View " + row.title + " on Apple Music");
          thumbnail(artLink, art.href, true);
          var badge = document.createElement("img");
          badge.src = "https://tools.applemediaservices.com/api/badges/listen-on-apple-music/badge/en-us?size=250x83";
          badge.alt = "Listen on Apple Music";
          badge.className = "ee-apple-badge";
          badge.loading = "lazy";
          badge.onerror = function () { artLink.remove(); };
          artLink.append(badge);
          item.append(artLink);
        }
        var link = document.createElement("a");
        link.href = "https://www.electriceyerock.com/p/album-reviews.html#ee-upcoming";
        link.textContent = humanDate(row.date) + " — " + row.title;
        item.append(link);
        list.append(item);
      });
      section.append(list);
      var social = document.getElementById("ee-social-media");
      if (social && social.parentNode === mount) mount.insertBefore(section, social);
      else mount.append(section);
    }).catch(function () { /* Album feed failure must not affect existing coverage. */ });
  }

  // Social posts are a separate optional feed, indexed by exact canonical artist slug.
  var socialFeed = "https://raw.githubusercontent.com/AyamGoonce/electric-eye-social-public/main/public/";
  var socialPageSize = 8;
  function socialDate(value) {
    if (typeof value !== "string" || !/^\d{4}-\d{2}-\d{2}$/.test(value)) return false;
    var d = new Date(value + "T12:00:00Z");
    return !isNaN(d.getTime()) && d.toISOString().slice(0, 10) === value;
  }

  function socialLink(value, platform) {
    var url = safeImage(value);
    if (!url || url.port || url.hash) return null;
    if (platform === "facebook" && /^(?:www\.|m\.)?facebook\.com$/.test(url.hostname)) {
      if (url.pathname === "/photo.php") return /^\?fbid=\d+$/.test(url.search) ? url : null;
      return url.pathname !== "/" && !url.search ? url : null;
    }
    if (platform === "instagram" && /^(?:www\.)?instagram\.com$/.test(url.hostname) &&
        /^\/p\/[A-Za-z0-9_-]+\/?$/.test(url.pathname) && !url.search) return url;
    return null;
  }

  // Article index thumbnails often use Blogger's 72px cropped variant.
  // Request the same photograph uncropped, without changing its host or identity.
  function socialImageResolution(url) {
    var upgraded = new URL(url.href);
    upgraded.pathname = upgraded.pathname.replace(
      /\/(?:s\d+|w\d+(?:-h\d+)?)(?:-[a-z0-9]+)*\/(?=[^/]+$)/i, "/s640/"
    );
    return upgraded.href;
  }

  function articleSocialThumbnail(item, group) {
    var t = group.thumbnail;
    if (!t || t.source !== "Electric Eye article photograph") return;
    var image = safeImage(t.url);
    var article = safeImage(t.article_url);
    if (!image || !article || image.port || article.port ||
        !/^(?:blogger\.googleusercontent\.com|[1-4]\.bp\.blogspot\.com)$/.test(image.hostname) ||
        !/^(?:www\.)?electriceyerock\.com$/.test(article.hostname) ||
        !/^\/\d{4}\/\d{2}\/[^/]+\.html$/.test(article.pathname)) return;
    var link = document.createElement("a");
    link.href = article.href;
    link.className = "ee-social-thumb";
    link.title = "Electric Eye article photograph";
    link.setAttribute("aria-label", "View the related Electric Eye article");
    var photo = document.createElement("img");
    photo.alt = "";
    photo.loading = "lazy";
    photo.decoding = "async";
    photo.src = socialImageResolution(image);
    photo.onerror = function () {
      if (photo.src !== image.href) {
        photo.src = image.href;
      } else {
        link.remove();
      }
    };
    link.append(photo);
    item.append(link);
  }

  function safeSocialPreview(value) {
    if (typeof value !== "string" || value.length > 2048 || /\s/.test(value)) return null;
    var u = safeImage(value);
    if (!u || u.port || u.hash || !/^(?:[a-z0-9-]+\.)*(?:fbcdn\.net|cdninstagram\.com)$/.test(u.hostname)) return null;
    for (var key of u.searchParams.keys()) {
      if (/token|secret|auth|password|credential/i.test(key)) return null;
    }
    try {
      if (/access_token\s*[=:]|github_pat_|\bEAA[A-Za-z0-9]{60,}/i.test(decodeURIComponent(value))) return null;
    } catch (_) { return null; }
    return u;
  }

  function socialThumbnail(item, group) {
    var t = group.social_thumbnail;
    var preview = t && safeSocialPreview(t.url);
    var post = t && socialLink(t.post_url, t.platform);
    if (!preview || !post || !group.posts.some(function (p) {
      return p.platform === t.platform && p.url === t.post_url;
    })) {
      articleSocialThumbnail(item, group);
      return;
    }
    var link = document.createElement("a");
    link.href = post.href;
    link.target = "_blank";
    link.rel = "noopener noreferrer";
    link.className = "ee-social-thumb";
    link.title = "View the original social post";
    link.setAttribute("aria-label", "View the original social post");
    var photo = document.createElement("img");
    photo.alt = "";
    photo.loading = "lazy";
    photo.decoding = "async";
    photo.referrerPolicy = "no-referrer";
    photo.onerror = function () {
      // Expired CDN signature or unavailable image: use the stable article
      // fallback, if one exists, instead of displaying a broken thumbnail.
      link.remove();
      var copy = item.querySelector(".ee-social-copy");
      articleSocialThumbnail(item, group);
      var fallback = item.querySelector(".ee-social-thumb");
      if (copy && fallback) item.insertBefore(fallback, copy);
    };
    photo.src = preview.href;
    link.append(photo);
    item.append(link);
  }

  async function loadSocial(slug) {
    var controller = new AbortController();
    var timeout = setTimeout(function () { controller.abort(); }, 12000);
    try {
      var response = await fetch(socialFeed + "current.json", {cache: "no-cache", signal: controller.signal});
      if (!response.ok) throw new Error("Social manifest unavailable");
      var manifest = await response.json();
      if (manifest.schema_version !== 1 || manifest.mode !== "public" ||
          !manifest.artists || typeof manifest.artists !== "object") throw new Error("Invalid social manifest");
      if (!Object.prototype.hasOwnProperty.call(manifest.artists, slug)) return [];
      var entry = manifest.artists[slug];
      if (!entry || !/^[a-f0-9]{64}$/.test(entry.sha256) ||
          entry.asset !== slug + "." + entry.sha256.slice(0, 16) + ".json" ||
          !Number.isSafeInteger(entry.count) || entry.count <= 0) throw new Error("Invalid social asset");
      response = await fetch(socialFeed + entry.asset, {signal: controller.signal});
      if (!response.ok) throw new Error("Social asset unavailable");
      var bytes = await response.arrayBuffer();
      var digest = Array.from(new Uint8Array(await crypto.subtle.digest("SHA-256", bytes)))
        .map(function (b) { return b.toString(16).padStart(2, "0"); }).join("");
      if (digest !== entry.sha256) throw new Error("Social checksum mismatch");
      var data = JSON.parse(new TextDecoder().decode(bytes));
      if (data.schema_version !== 1 || data.artist_slug !== slug ||
          !Array.isArray(data.groups) || data.groups.length !== entry.count) throw new Error("Invalid social payload");
      return data.groups.filter(function (group) {
        return group && socialDate(group.date) && Array.isArray(group.posts) &&
          group.posts.length >= 1 && group.posts.length <= 2 && group.posts.every(function (post) {
            return post && socialDate(post.date) && typeof post.excerpt === "string" &&
              post.excerpt.length <= 560 && socialLink(post.url, post.platform);
          }) && new Set(group.posts.map(function (p) { return p.platform; })).size === group.posts.length;
      }).sort(function (a,b) { return b.date.localeCompare(a.date); });
    } finally { clearTimeout(timeout); }
  }

  function renderSocial() {
    var mount = document.getElementById("ee-artist-results");
    if (!mount || !mount.dataset.ready || !mount.querySelector("h1") ||
        mount.dataset.socialRequested) return;
    mount.dataset.socialRequested = "1";
    var slug = new URLSearchParams(location.search).get("artist") ||
      (location.pathname.match(/\/artist\/([^/]+)\/?$/) || [])[1] || "";
    try { slug = decodeURIComponent(slug); } catch (_) { return; }
    if (!/^[a-z0-9]+(?:-[a-z0-9]+)*$/.test(slug)) return;
    loadSocial(slug).then(function (groups) {
      if (!groups.length) return;
      var section = document.createElement("section");
      section.id = "ee-social-media";
      text(section, "h2", "Social Media");
      var list = document.createElement("ul");
      section.append(list);
      var shown = 0;
      var more = document.createElement("button");
      more.type = "button";
      more.className = "ee-social-more";
      var appendPage = function () {
        groups.slice(shown, shown + socialPageSize).forEach(function (group) {
          var item = document.createElement("li");
          item.className = "ee-article-card ee-social-card";
          socialThumbnail(item, group);
          var copy = document.createElement("div");
          copy.className = "ee-social-copy";
          var time = text(copy, "time", humanDate(group.date));
          time.dateTime = group.date;
          var excerpt = group.posts.find(function (p) { return p.excerpt.trim(); });
          if (excerpt) {
            var caption = text(copy, "p", excerpt.excerpt, "ee-social-excerpt");
            caption.title = excerpt.excerpt;
          }
          var links = document.createElement("div");
          links.className = "ee-social-links";
          group.posts.forEach(function (post) {
            var link = document.createElement("a");
            link.href = socialLink(post.url, post.platform).href;
            link.target = "_blank";
            link.rel = "noopener noreferrer";
            link.textContent = post.platform === "facebook" ? "Facebook" : "Instagram";
            links.append(link);
          });
          copy.append(links);
          item.append(copy);
          list.append(item);
        });
        shown = Math.min(shown + socialPageSize, groups.length);
        more.textContent = "Show more (" + (groups.length - shown) + " remaining)";
        more.hidden = shown === groups.length;
      };
      more.addEventListener("click", appendPage);
      appendPage();
      section.append(more);
      mount.append(section);
    }).catch(function () { /* Keep all original archive sections available on feed failure. */ });
  }

  function renderWithAlbums() {
    render();
    renderAlbums();
    renderSocial();
  }

  document.addEventListener("DOMContentLoaded", renderWithAlbums);
  document.addEventListener("ee:content-index-ready", renderWithAlbums);
  document.addEventListener("ee:concert-data-ready", renderWithAlbums);
  document.addEventListener("ee:genre-data-ready", renderWithAlbums);
  document.addEventListener("ee:concert-data-error", function () {
    var mount = document.getElementById("ee-artist-results");
    if (mount) mount.dataset.concertDataFailed = "1";
    renderWithAlbums();
  });

  renderWithAlbums();
}());

