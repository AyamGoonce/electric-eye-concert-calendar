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

  function renderExternalLinks(title, artist, slug, index) {
    if (!artist || !/^[a-z0-9]+(?:-[a-z0-9]+)*$/.test(slug)) return;
    var links = {}, row;
    var identity = artist.identity || {};
    // A reviewed band fallback is a display-only relation, never a personal
    // external-link registry entry. Require an exact, visible index target.
    var fallbackName = identity.externalProfileFallback;
    var fallbackSlug = typeof fallbackName === "string" ? slugify(fallbackName) : "";
    var fallbackArtist = fallbackSlug && fallbackSlug !== slug && index.artists[fallbackSlug];
    if (!fallbackArtist || fallbackArtist.n !== fallbackName ||
        (fallbackArtist.identity || {}).hideFromArtistIndex ||
        ![].concat(identity.searchLinks || [], identity.associatedActs || []).includes(fallbackName)) fallbackArtist = null;
    var fallbackLinks = {};
    var aid = identity.appleIdentityConfidence === "HIGH" && /^[1-9][0-9]{0,19}$/.test(String(identity.appleArtistId)) ? String(identity.appleArtistId) : "";
    if (artist.os) links.website = artist.os;
    if (aid) links.appleMusic = "https://music.apple.com/artist/" + aid;
    function draw() {
      var fresh = document.createElement("span");
      fresh.className = "ee-artist-external";
      var showFallback = fallbackArtist && !Object.keys(externalPlatforms).some(function (platform) {
        return safeProfile(platform, links[platform]);
      });
      var displayedLinks = showFallback ? fallbackLinks : links;
      if (showFallback) {
        var related = document.createElement("a");
        related.href = "/artist/" + fallbackSlug + "/";
        related.textContent = fallbackName + " — band profiles";
        fresh.append(related);
      }
      Object.keys(externalPlatforms).forEach(function (platform) {
        var url = safeProfile(platform, displayedLinks[platform]);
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
        link.setAttribute("aria-label", externalPlatforms[platform] + " — " + (showFallback ? fallbackName + " (band)" : artist.n));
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
      if (!data || data.schemaVersion !== 1 || !data.artists) return;
      if (fallbackArtist && Object.prototype.hasOwnProperty.call(data.artists, fallbackSlug)) {
        var band = data.artists[fallbackSlug];
        var bandIdentity = fallbackArtist.identity || {};
        var bandAid = bandIdentity.appleIdentityConfidence === "HIGH" ? String(bandIdentity.appleArtistId) : "";
        if (band && band.name === fallbackName && band.links &&
            !(bandAid && band.anchors && band.anchors.apple && band.anchors.apple !== bandAid)) {
          Object.keys(externalPlatforms).forEach(function (platform) {
            var item = band.links[platform];
            if (!item || !/^(verified|corroborated)$/.test(item.confidence) ||
                !Array.isArray(item.evidence) || !item.evidence.length || !safeProfile(platform, item.url)) return;
            if (platform === "appleMusic" && bandAid && item.url.replace(/\/$/, "").split("/").pop() !== bandAid) return;
            fallbackLinks[platform] = item.url;
          });
        }
      }
      if (!Object.prototype.hasOwnProperty.call(data.artists, slug)) { draw(); return; }
      var record = data.artists[slug];
      if (!record || record.name !== artist.n || !record.links) { draw(); return; }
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

  // Presentation only: canonical slugs, identity evidence and link validators
  // remain owned by the existing archive renderer.
  function artistPhotoUrl(url, size) {
    var upgraded = new URL(url.href);
    if (/^(?:blogger\.googleusercontent\.com|[1-4]\.bp\.blogspot\.com)$/.test(upgraded.hostname)) {
      upgraded.pathname = upgraded.pathname.replace(
        /\/(?:s\d+|w\d+(?:-h\d+)?)(?:-[a-z0-9]+)*\/(?=[^/]+$)/i, "/s" + size + "/"
      );
      // Blogger's 2021–22 asset format uses an equals-size suffix rather
      // than a size directory and filename.
      if(upgraded.hostname==="blogger.googleusercontent.com" &&
         /^\/img\/a\/[A-Za-z0-9_-]+(?:=(?:s\d+|w\d+(?:-h\d+)?)(?:-[a-z0-9]+)*)?$/i.test(upgraded.pathname)){
        upgraded.pathname=upgraded.pathname.split("=")[0]+"=s"+size;
      }
    }
    return upgraded.href;
  }

  // Blogger's YouTube media$thumbnail is often the 120x90 default.
  // Request the same video ID's larger variants, never a different video.
  // YouTube can return a tiny placeholder with HTTP 200: check decoded size.
  function youtubeHeroVariants(url) {
    if (!/^(?:img\.youtube\.com|i[0-9]*\.ytimg\.com)$/.test(url.hostname)) return null;
    var match = url.pathname.match(/^\/(vi|vi_webp)\/([A-Za-z0-9_-]{11})\/[^/]+$/);
    if (!match) return [];
    var ext = match[1] === "vi_webp" ? ".webp" : ".jpg";
    return ["maxresdefault", "hq720"].map(function (name) {
      return url.origin + "/" + match[1] + "/" + match[2] + "/" + name + ext;
    });
  }

  function artistPhoto(parent, value, href, options) {
    var url = safeImage(value);
    if (!url) return false;
    var link = document.createElement("a");
    link.className = options.hero ? "ee-hero-photo" : "ee-card-photo";
    if (options.cover && options.hero) link.className += " ee-cover-photo";
    link.href = href;
    var image = document.createElement("img");
    image.alt = options.hero ? options.caption : "";
    image.loading = options.hero ? "eager" : "lazy";
    image.decoding = "async";
    if (options.hero) image.fetchPriority = "high";
    else {
      link.tabIndex = -1;
      link.setAttribute("aria-hidden", "true");
    }
    var videoVariants = (options.hero || options.verifyVideo) ? youtubeHeroVariants(url) : null;
    var attempts = videoVariants === null ?
      Array.from(new Set([artistPhotoUrl(url, options.hero ? 1600 : 900), url.href])) :
      videoVariants;
    var attempt = 0;
    function rejected() {
      link.remove();
      if (options.onRejected) options.onRejected();
      else if (options.hero) parent.className += " ee-hero-no-image";
      else parent.className += " ee-text-card";
    }
    function nextImage() {
      attempt++;
      if (attempt < attempts.length) image.src = attempts[attempt];
      else rejected();
    }
    image.onerror = nextImage;
    if (videoVariants !== null) {
      image.hidden = true;
      image.onload = function () {
        // A 120x90 or 480x360 fallback is not a suitable full-width hero.
        // 960x540 is a minimum, not a guarantee of visual sharpness.
        if (image.naturalWidth >= 960 && image.naturalHeight >= 540) {
          image.hidden = false;
        } else nextImage();
      };
    }
    if (!attempts.length) return false;
    link.append(image);
    if (options.hero) text(link, "span", options.caption, "ee-photo-caption");
    parent.append(link);
    image.src = attempts[0];
    return true;
  }

  function heroArticles(index, artist, artistName) {
    if (!artist) return [];
    // hc is authoritative, including an explicit empty list. Preserve the
    // article's original thumbnail and use the separately reviewed image.
    if (Array.isArray(artist.hc)) {
      return artist.hc.filter(function (candidate) {
        return candidate && Number.isInteger(candidate.id) &&
          ((artist.ar || []).includes(candidate.id) || candidate.reviewedSource === true) &&
          index.articles[candidate.id] && safeImage(candidate.im);
      }).map(function (candidate) {
        return Object.assign({}, index.articles[candidate.id], {im:candidate.im});
      });
    }
    // Transitional compatibility with a previously published index only.
    var names = [artistName].concat(artist.al || []).map(slugify).filter(Boolean);
    var articles = (artist.ar || []).map(function (id) {
      return index.articles[id];
    }).filter(function (article) {
      return article && safeImage(article.im);
    }).sort(function (a,b) { return b.d.localeCompare(a.d); });
    function named(article) {
      var title = "-" + slugify(article.t) + "-";
      return names.some(function (name) { return title.includes("-" + name + "-"); });
    }
    // Prefer concert reviews, then every other editorial category, and
    // reserve news for artists with no usable non-news artwork.
    // Within each category keep the reviewed title-match rule and chronology.
    // Image validation can advance to the next candidate without reordering.
    var groups = [
      articles.filter(function (article) { return article.y === "concert_review"; }),
      articles.filter(function (article) { return article.y !== "concert_review" && article.y !== "news"; }),
      articles.filter(function (article) { return article.y === "news"; })
    ];
    return groups.flatMap(function (group) {
      return group.filter(named).concat(group.filter(function (article) {
        return !named(article);
      }));
    });
  }

  function renderArtistHero(header, candidates) {
    var position = 0;
    function nextArticle() {
      while (position < candidates.length) {
        var article = candidates[position++];
        if (artistPhoto(header, article.im, article.u, {
          hero: true, cover: article.y === "album_review", caption: article.t,
          onRejected: nextArticle
        })) return;
      }
      header.className += " ee-hero-no-image";
    }
    nextArticle();
  }

  function displayArtistName(artist, artistName) {
    // A reviewed spelling with diacritics may be used for presentation only.
    // Do not change the canonical name, slug or registry lookup.
    return (artist && (artist.al || []).find(function (name) {
      return slugify(name) === slugify(artistName) &&
        /[\u0300-\u036f]/.test(String(name).normalize("NFD")) &&
        !/[\u0300-\u036f]/.test(String(artistName).normalize("NFD"));
    })) || artistName;
  }

  function renderArtistGenres(copy, artist, artistName, genreData, slug) {
    var reviewed = (genreData.reviewGenres || {})[slug];
    var genres = (genreData.genres || []).filter(function (genre) {
      if (reviewed) return (reviewed.filter || []).includes(genre.name);
      // A canonical indexed artist missing reviewed membership may be an
      // ambiguous identity. Never recover another artist's genres via alias.
      if (artist) return false;
      return (genre.artists || []).some(function (name) {
        return name === artistName;
      });
    });
    if (!genres.length) return;
    var tags = document.createElement("div");
    tags.className = "ee-genre-tags";
    genres.forEach(function (genre) {
      var link = text(tags, "a", genre.name);
      link.href = "/genre/" + slugify(genre.name) + "/";
    });
    copy.append(tags);
  }

  // Relationships are derived only from typed identity evidence and direct
  // genre assignments. Search links and shared article mentions are not proof.
  function relatedArtists(index, artist, slug, genreData) {
    var visible = Object.entries(index.artists || {}).filter(function (entry) {
      return /^[a-z0-9]+(?:-[a-z0-9]+)*$/.test(entry[0]) &&
        entry[1] && entry[1].n && !(entry[1].identity || {}).hideFromArtistIndex;
    });
    var aliases = new Map();
    visible.forEach(function (entry) {
      [entry[1].n].concat(entry[1].al || []).forEach(function (name) {
        var key = slugify(name);
        if (!key) return;
        if (!aliases.has(key)) aliases.set(key, new Set());
        aliases.get(key).add(entry[0]);
      });
    });
    function resolve(name) {
      var slugs = aliases.get(slugify(name));
      return slugs && slugs.size === 1 ? Array.from(slugs)[0] : "";
    }
    function vals(a, field) {
      var v = (a.identity || {})[field];
      return Array.isArray(v) ? v.filter(function (name) { return typeof name === "string" && name.trim(); }) : [];
    }
    function contains(a, field, target) {
      return vals(a, field).some(function (name) { return resolve(name) === target; });
    }
    function members(a) {
      return vals(a, "members").concat(vals(a, "formerMembers"));
    }
    function sameMember(a,b) {
      var x = resolve(a), y = resolve(b);
      // An unindexed full name can establish a shared member; never infer a
      // relationship from an ambiguous indexed alias or an isolated first name.
      return x && y ? x === y : !aliases.has(slugify(a)) && !aliases.has(slugify(b)) &&
        slugify(a) === slugify(b) && slugify(a).includes("-");
    }
    var allGenres = (genreData.genres || []).map(function (g) {
      var ids = new Set((g.directArtists || []).map(resolve).filter(Boolean));
      return {name:g.name, ids:ids, parent:g.parent};
    }).filter(function(g) {
      return g.name && g.ids.size > 0 && (g.parent || g.ids.size <= 30);
    });
    var genres=allGenres.filter(function(g){return g.ids.has(slug);});
    var candidates = visible.filter(function (entry) { return entry[0] !== slug; }).map(function(entry) {
      var id = entry[0], candidate = entry[1], score = 0, reason = "";
      if (contains(artist,"members",id)) { score=100; reason="Band member"; }
      else if (contains(artist,"formerMembers",id)) { score=98; reason="Former member"; }
      else if (contains(candidate,"members",slug)) { score=100; reason="Band"; }
      else if (contains(candidate,"formerMembers",slug)) { score=98; reason="Former band"; }
      else if (contains(artist,"sideProjects",id) || contains(candidate,"sideProjects",slug)) { score=94; reason="Side project"; }
      else if (contains(artist,"associatedActs",id) || contains(candidate,"associatedActs",slug)) { score=90; reason="Associated act"; }
      else {
        var shared = members(artist).filter(function(a) {
          return members(candidate).some(function(b) { return sameMember(a,b); });
        });
        if (shared.length) {
          score = 80 + Math.min(shared.length, 5);
          reason = "Shared member" + (shared.length > 1 ? "s" : "") + " · " + shared.slice(0,2).join(", ");
        } else if (contains(artist,"collaborators",id) || contains(candidate,"collaborators",slug)) {
          score=75; reason="Collaborator";
        }
      }
      var common = genres.filter(function(g){return g.ids.has(id);}).sort(function(a,b){
        return a.ids.size-b.ids.size || a.name.localeCompare(b.name);
      });
      var ownGenreCount=allGenres.filter(function(g){return g.ids.has(id);}).length;
      var similarity=common.length / Math.max(1,genres.length+ownGenreCount-common.length);
      return {slug:id,artist:candidate,score:score,reason:reason,common:common,similarity:similarity,
        coverage:(candidate.da || candidate.ar || []).length};
    });
    var direct = candidates.filter(function(c){return c.score;}).sort(function(a,b){
      return b.score-a.score || b.coverage-a.coverage || a.slug.localeCompare(b.slug);
    });
    var peers = candidates.filter(function(c){return !c.score && c.common.length;}).sort(function(a,b){
      return b.similarity-a.similarity || b.common.length-a.common.length || a.common[0].ids.size-b.common[0].ids.size ||
        b.coverage-a.coverage || a.slug.localeCompare(b.slug);
    }).map(function(c){c.reason=c.common[0].name;return c;});
    // Reserve room for two genre peers when available, then fill up to six.
    var first = direct.slice(0,6-Math.min(2,peers.length));
    var firstPeers = peers.slice(0,6-first.length);
    return first.concat(firstPeers, direct.slice(first.length), peers.slice(firstPeers.length)).slice(0,30);
  }

  function renderRelatedArtists(mount,index,artist,slug,genreData) {
    if (!artist) return;
    var related = relatedArtists(index,artist,slug,genreData);
    if (!related.length) return;
    var section = document.createElement("section");
    section.id="ee-related-artists";
    text(section,"h2","Related Artists");
    var list=document.createElement("ul");
    var shown=0, more=document.createElement("button");
    more.type="button";more.className="ee-social-more";
    function appendPage(){
    related.slice(shown,shown+6).forEach(function(item) {
      var card=document.createElement("li");
      card.className="ee-article-card ee-related-card";
      var href="/artist/"+item.slug+"/";
      var candidates=heroArticles(index,item.artist,item.artist.n), next=0;
      var copy=document.createElement("div");
      function nextPhoto() {
        while(next<candidates.length) {
          var a=candidates[next++];
          if(artistPhoto(card,a.im,href,{hero:false,verifyVideo:true,onRejected:nextPhoto})) {
            // Keep the text underneath even when an asynchronous photo fails.
            copy.remove();
            card.append(copy);
            return;
          }
        }
        card.className+=" ee-text-card";
      }
      var link=text(copy,"a",displayArtistName(item.artist,item.artist.n));
      link.href=href;
      text(copy,"p",item.reason,"ee-related-reason");
      card.append(copy);
      nextPhoto();
      list.append(card);
    });
    shown=Math.min(shown+6,related.length);
    more.hidden=shown>=related.length;
    more.textContent="Show more ("+(related.length-shown)+" remaining)";
    }
    more.addEventListener("click",appendPage);
    section.append(list);
    section.append(more);
    mount.append(section);
    appendPage();
  }

  function galleryPhotoUrl(value) {
    var url=safeImage(value);
    if(!url || !/^(?:blogger\.googleusercontent\.com|[1-4]\.bp\.blogspot\.com)$/.test(url.hostname) ||
       url.port || url.search || url.hash) return "";
    var legacy=url.hostname==="blogger.googleusercontent.com" &&
      /^\/img\/a\/[A-Za-z0-9_-]+(?:=(?:s\d+|w\d+(?:-h\d+)?)(?:-[a-z0-9]+)*)?$/i.test(url.pathname);
    if(!legacy && (!/\.(?:jpe?g|png)$/i.test(url.pathname) ||
       !/\/(?:s\d+|w\d+(?:-h\d+)?)(?:-[a-z0-9]+)*\/(?=[^/]+$)/i.test(url.pathname))) return "";
    return artistPhotoUrl(url,900);
  }

  function galleryDay() {
    var parts={};
    new Intl.DateTimeFormat("en-GB",{timeZone:"Europe/Paris",year:"numeric",month:"2-digit",day:"2-digit"})
      .formatToParts(new Date()).forEach(function(p){parts[p.type]=p.value;});
    return Math.floor(Date.UTC(+parts.year,+parts.month-1,+parts.day)/86400000);
  }

  function rotate(values,offset) {
    if(!values.length) return [];
    var n=((offset%values.length)+values.length)%values.length;
    return values.slice(n).concat(values.slice(0,n));
  }

  function galleryCandidates(index,artist,day) {
    var seen=new Set(), candidates=[];
    // Authoritative gallery eligibility is separate from editorial articles
    // and portraits. Older published assets retain direct-only behavior.
    // The newest performance and publication remain pinned when available.
    var reviewIds=Array.isArray(artist.ga)?artist.ga:(artist.da || []);
    var reviews=reviewIds.map(function(id){return index.articles[id];}).filter(function(a){
      return a && (a.y==="concert_review" || a.reviewArchive===true) && Array.isArray(a.gp) &&
        /^https:\/\/(?:www\.)?electriceyerock\.com\/\d{4}\/\d{2}\/[^/?#]+\.html$/.test(a.u);
    }).map(function(a){
      var urls=Array.from(new Set(a.gp.map(galleryPhotoUrl).filter(Boolean)));
      // Offset rotation by article identity to avoid synchronized frames.
      var salt=Array.from(a.u).reduce(function(n,c){return (n*31+c.charCodeAt(0))>>>0;},0);
      return {article:a,photos:rotate(urls,day+salt)};
    }).filter(function(row){return row.photos.length;}).sort(function(a,b){
      return (b.article.d||"").localeCompare(a.article.d||"") || b.article.u.localeCompare(a.article.u);
    });
    function take(row,count){
      while(row && row.photos.length && count>0 && candidates.length<48){
        var url=row.photos.shift();
        if(seen.has(url)) continue;
        seen.add(url);candidates.push({url:url,article:row.article});count--;
      }
    }
    if(!reviews.length) return candidates;
    var latest=reviews[0];
    var published=reviews.slice().sort(function(a,b){
      return (b.article.pd||b.article.d||"").localeCompare(a.article.pd||a.article.d||"") ||
        (b.article.d||"").localeCompare(a.article.d||"");
    })[0];
    take(latest,3);
    if(published!==latest) take(published,2);
    // Rotate older shows each Paris day. Round-robin through their remaining
    // frames, retaining the latest-show guarantees and avoiding duplicates.
    var others=rotate(reviews.filter(function(r){return r!==latest&&r!==published;}),day);
    var order=others.concat(latest,published!==latest?[published]:[]);
    while(candidates.length<48 && order.some(function(r){return r.photos.length;})){
      order.forEach(function(r){take(r,1);});
    }
    return candidates;
  }

  function renderLivePhotography(mount,index,artist) {
    if(!artist) return;
    var candidates=galleryCandidates(index,artist,galleryDay());
    if(!candidates.length) return;
    var section=document.createElement("section");
    section.id="ee-live-photography";
    text(section,"h2","Live Photography");
    var list=document.createElement("ul");
    section.append(list);
    var more=document.createElement("button"), shown=0;
    more.type="button";more.className="ee-social-more";
    function appendPage(){
      var batch=candidates.slice(shown,shown+12);
      shown+=batch.length;
      batch.forEach(function(p){
        var card=document.createElement("li"), link=document.createElement("a");
        link.href=p.article.u;link.className="ee-gallery-photo";
        var image=document.createElement("img");
        image.alt="";image.loading="lazy";image.decoding="async";
        image.onerror=function(){
          card.remove();
          if(!list.children.length && shown<candidates.length) appendPage();
          if(!list.children.length && shown>=candidates.length){
            section.remove();renderSectionNavigation(mount);
          }
        };
        link.append(image);
        text(link,"span",p.article.t,"ee-photo-caption");
        card.append(link);list.append(card);image.src=p.url;
      });
      more.hidden=shown>=candidates.length;
      more.textContent="Show more ("+(candidates.length-shown)+" remaining)";
    }
    more.addEventListener("click",appendPage);
    section.append(more);mount.append(section);appendPage();
  }

  function artistSections(mount) {
    return Array.from(mount.children).filter(function (node) {
      return String(node.tagName).toLowerCase() === "section";
    });
  }

  function renderSectionNavigation(mount) {
    // Optional feeds can finish in any order; keep the two exploration
    // sections after social media and any future forum section.
    ["ee-live-photography", "ee-related-artists"].forEach(function(id) {
      var section = artistSections(mount).find(function(node){return node.id === id;});
      if(section){ section.remove(); mount.append(section); }
    });
    var nav = mount.querySelector(".ee-section-nav");
    if (!nav) return;
    // Keep section labels and order in sync with independently loaded feeds.
    Array.from(nav.children).forEach(function (node) { node.remove(); });
    artistSections(mount).forEach(function (section) {
      var heading = section.querySelector("h2");
      if (!heading) return;
      var key = slugify(heading.textContent);
      section.id = section.id || "ee-" + key;
      section.dataset.section = key;
      var link = text(nav, "a", heading.textContent);
      link.href = "#" + section.id;
    });
    nav.hidden = !nav.children.length;
  }

  function insertUpcomingSection(mount, section) {
    var firstEditorial = artistSections(mount).find(function (entry) {
      var heading = entry.querySelector("h2");
      return heading && !/^Upcoming /.test(heading.textContent);
    });
    if (firstEditorial) mount.insertBefore(section, firstEditorial);
    else mount.append(section);
  }

  // Manual, single responsive unit on an explicitly approved live artist route.
  // Never run on previews, candidates, query overrides, or without a functioning
  // certified CMP. The provider handles the actual TCF consent decision.
  function prepareArchiveAd(mount, slug) {
    var client=mount.dataset.eeAdClient, slot=mount.dataset.eeAdSlot;
    // Explicit consent-only test: initialize Google's published message without
    // creating ad units or pushing ad requests. Never on preview hosts.
    var params=typeof URLSearchParams === "function" ? new URLSearchParams(location.search) : null;
    if(location.protocol==="https:" && location.hostname==="archive.electriceyerock.com" &&
       location.pathname==="/artist/"+slug+"/" &&
       params && params.get("fc")==="alwaysshow" && params.get("fctype")==="gdpr"){
      if(!document.querySelector('script[src="https://pagead2.googlesyndication.com/pagead/js/adsbygoogle.js?client=ca-pub-1626857871792797"]')){
        var cmp=document.createElement("script");
        cmp.async=true;
        cmp.crossOrigin="anonymous";
        cmp.src="https://pagead2.googlesyndication.com/pagead/js/adsbygoogle.js?client=ca-pub-1626857871792797";
        document.head.append(cmp);
      }
      return;
    }
    if (!/^ca-pub-\d{16}$/.test(client || "") || !/^\d{6,16}$/.test(slot || "") ||
        location.protocol !== "https:" || location.hostname !== "archive.electriceyerock.com" ||
        location.pathname !== "/artist/"+slug+"/" ||
        (location.search && (!params || Array.from(params.keys()).some(function(key){return !/^utm_[a-z0-9_]+$/i.test(key) && !/^(fbclid|gclid|msclkid)$/i.test(key); }))) ||
        mount.dataset.archiveAdRequested) return;
    if(typeof document === "undefined" && typeof window.__tcfapi !== "function") return;
    var placed=false;
    function subscribe(){
      if(typeof window.__tcfapi !== "function") return false;
      mount.dataset.archiveAdRequested="1";
      window.__tcfapi("addEventListener",2,function(data,success){
        if(!success || !data || placed ||
           !(data.gdprApplies===false || data.eventStatus==="tcloaded" || data.eventStatus==="useractioncomplete")) return;
        placed=true;
        if(data.listenerId) window.__tcfapi("removeEventListener",2,function(){},data.listenerId);
        var editorial=artistSections(mount).filter(function(section){
          var h=section.querySelector("h2");
          return h && Object.keys(headings).some(function(k){return headings[k]===h.textContent;});
        });
        for(var i=1;i<editorial.length && i<=5;i+=2){
          var block=document.createElement("div");
          block.className="ee-archive-ad";
          block.setAttribute("aria-label","Advertisement");
          block.style.cssText="margin:24px auto;text-align:center;max-width:728px;width:100%";
          var unit=document.createElement("ins");
          unit.className="adsbygoogle";
          unit.style.cssText="display:block;width:100%;height:"+(window.innerWidth<768?"50":"90")+"px";
          unit.setAttribute("data-ad-client",client);
          unit.setAttribute("data-ad-slot",slot);
          block.append(unit);
          mount.insertBefore(block,editorial[i]);
          try {(window.adsbygoogle=window.adsbygoogle||[]).push({});}
          catch (_) {block.remove();}
        }
      });
      return true;
    }
    try {
      if(typeof document==="undefined"){subscribe();return;}
      if(!document.querySelector('script[src="https://pagead2.googlesyndication.com/pagead/js/adsbygoogle.js?client='+client+'"]')){
        var script=document.createElement("script");
        script.async=true;
        script.crossOrigin="anonymous";
        script.src="https://pagead2.googlesyndication.com/pagead/js/adsbygoogle.js?client="+client;
        document.head.append(script);
      }
      var privacy=document.createElement("button");
      privacy.type="button";
      privacy.textContent="Privacy and cookie settings";
      privacy.addEventListener("click",function(){
        if(window.googlefc && typeof window.googlefc.showRevocationMessage==="function") window.googlefc.showRevocationMessage();
      });
      mount.append(privacy);
      if(!subscribe()){
        var attempts=0;
        var timer=setInterval(function(){try{if(subscribe() || ++attempts>=120)clearInterval(timer);}catch(_){clearInterval(timer);}},500);
      }
    } catch (_) { /* Fail closed if consent initialization fails. */ }
  }

  // Fit only the name, not the independently sized profile links.
  function fitArtistTitle(copy, title, name) {
    if (!name.style || typeof getComputedStyle !== "function" || typeof window.addEventListener !== "function" || typeof requestAnimationFrame !== "function") return;
    var frame = 0;
    function fit() {
      frame = 0;
      name.style.fontSize = "";
      var style = getComputedStyle(name);
      var size = parseFloat(style.fontSize);
      var width = name.clientWidth;
      if (!width || !size) return;
      var probe = document.createElement("span");
      probe.style.cssText = "position:absolute;visibility:hidden;white-space:nowrap;pointer-events:none";
      name.append(probe);
      var longest = 0;
      name.firstChild.textContent.split(/\s+/).forEach(function(word) {
        probe.textContent = word;
        longest = Math.max(longest, probe.getBoundingClientRect().width);
      });
      probe.remove();
      if (longest > width) name.style.fontSize = Math.floor(size * Math.max(1, width - 2) / longest * 10) / 10 + "px";
    }
    function schedule() {
      if (!frame) frame = requestAnimationFrame(fit);
    }
    if (typeof ResizeObserver === "function") {
      var lastWidth = -1;
      new ResizeObserver(function(entries) {
        var width = entries[0].contentRect.width;
        if (width !== lastWidth) { lastWidth = width; schedule(); }
      }).observe(copy);
    }
    window.addEventListener("resize", schedule);
    if (document.fonts && document.fonts.ready) document.fonts.ready.then(schedule);
    fit();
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

    var articleIds = artist ? (artist.ar || []) : [];
    var header = document.createElement("header");
    header.className = "ee-hero";
    var copy = document.createElement("div");
    copy.className = "ee-hero-copy";
    var home = text(copy, "a", "Electric Eye", "ee-page-kicker ee-home-link");
    home.href = "https://www.electriceyerock.com/p/welcome-to-electric-eye.html";
    var title = text(copy, "h1", displayArtistName(artist, artistName), "ee-artist-title");
    var name = title;
    if (typeof getComputedStyle === "function" && title.style) {
      title.textContent = "";
      name = text(title, "span", displayArtistName(artist, artistName), "ee-artist-name");
    }
    renderExternalLinks(title, artist, slug, index);
    renderArtistGenres(copy, artist, artistName, genreData, slug);
    if (articleIds.length) {
      text(copy, "p", articleIds.length + " archive " + (articleIds.length === 1 ? "article" : "articles"), "ee-hero-count");
    } else {
      text(copy, "p", matchedEvents.length ? "Concert dates and Electric Eye archive connections." : "Electric Eye artist archive.", "ee-hero-count");
    }
    header.append(copy);
    renderArtistHero(header, heroArticles(index, artist, artistName));
    mount.append(header);
    fitArtistTitle(copy, title, name);

    var sectionNav = document.createElement("nav");
    sectionNav.className = "ee-section-nav";
    sectionNav.setAttribute("aria-label", "Artist page sections");
    mount.append(sectionNav);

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

            if (!artistPhoto(item, article.im, article.u, {hero:false})) item.className += " ee-text-card";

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
          link.href = calendarUrl+"#event-"+event.i;
          artistPhoto(item, event.im, link.href, {hero:false});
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
      insertUpcomingSection(mount, concertSection);
    }
    renderLivePhotography(mount,index,artist);
    renderRelatedArtists(mount,index,artist,slug,genreData);
    var staticArchive = document.getElementById("ee-static-archive");
    if (staticArchive) staticArchive.remove();
    renderSectionNavigation(mount);
    prepareArchiveAd(mount,slug);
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
      insertUpcomingSection(mount, section);
      renderSectionNavigation(mount);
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
      renderSectionNavigation(mount);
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



