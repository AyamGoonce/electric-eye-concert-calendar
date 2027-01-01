/* Electric Eye Forum Bridge — standalone, read-only preview. */
(function (root, factory) {
  'use strict';
  const api = factory();
  if (typeof module === 'object' && module.exports) module.exports = api;
  if (typeof window !== 'undefined') window.ElectricEyeForumBridge = api;
  else if (typeof module !== 'object' || !module.exports) root.ElectricEyeForumBridge = api;
})(typeof globalThis !== 'undefined' ? globalThis : this, function () {
  'use strict';
  const fold = s => String(s).normalize('NFC').toLocaleLowerCase('en-US');
  const word = /[\p{L}\p{N}\p{M}_]/u;
  const escape = s => s.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
  const slugPattern = /^[a-z0-9]+(?:-[a-z0-9]+)*$/;
  const ambiguous = new Set(['the answer','the darkness','the gathering','the mission','the residents','the sirens','the subways','the horrors','the vaccines','the warning','the smile','the damned','the dip','the the','the divine comedy','the musical box','the last in line','the pretty reckless','white lion','black keys','the black keys','the band','the who','fish','bread','yes','live','kiss','tool','europe','asia','boston','journey','genesis','go','conversation','the cult','the police','the cars','the doors','the cure','the clash','the fall','the dead','the national']);
  const reviewedDistinctive = new Set(['metallica','megadeth','motorhead','motörhead','rammstein','sepultura','opeth','aerosmith','soundgarden','radiohead']);
  // Single words default to explicit context; only reviewed distinctive names bypass it.
  function needsContext(name, artist) {
    const n = fold(name);
    return ambiguous.has(n) || artist.ambiguityClass !== 'distinctive' ||
      (!/\s/u.test(n) && !reviewedDistinctive.has(n) && !/[/!]/u.test(n));
  }
  function makeMatcher(index) {
    // v1 compact dictionary is a lossless projection of matching fields, including hidden owners.
    if (index && index.format === 'ee-forum-dictionary' && index.schemaVersion === 1 && Array.isArray(index.records)) {
      index = {artists:index.records.map(row=>{
        if (!Array.isArray(row) || row.length !== 6 || (row[3] !== 0 && row[3] !== 1) || !Array.isArray(row[4]) || !Array.isArray(row[5])) throw new Error('Invalid compact artist record');
        return {slug:row[0],canonicalName:row[1],ambiguityClass:row[2],hideFromArtistIndex:row[3]===1,aliases:row[4],alternateSpellings:row[5]};
      })};
    }
    if (!index || !Array.isArray(index.artists)) throw new Error('Invalid published artist index');
    const owners = new Map(), slugs = new Set(), allSlugs = new Set();
    for (const artist of index.artists) {
      if (!artist || !slugPattern.test(artist.slug || '') || typeof artist.canonicalName !== 'string' || !artist.canonicalName.trim() || !['distinctive','ambiguous','common_word'].includes(artist.ambiguityClass) || (artist.hideFromArtistIndex !== undefined && typeof artist.hideFromArtistIndex !== 'boolean') || [artist.aliases,artist.alternateSpellings].some(v=>v!==undefined && (!Array.isArray(v)||v.some(n=>typeof n!=='string')))) throw new Error('Invalid artist record');
      if (allSlugs.has(artist.slug)) throw new Error('Duplicate artist slug');
      allSlugs.add(artist.slug);
      if (!artist.hideFromArtistIndex) slugs.add(artist.slug);
      for (const name of [artist.canonicalName, ...(artist.aliases || []), ...(artist.alternateSpellings || [])]) {
        if (typeof name !== 'string' || name.trim().length < 2 || name.length > 120 || name !== name.trim()) continue;
        const key = fold(name);
        if (!owners.has(key)) owners.set(key, new Map());
        const bySlug = owners.get(key);
        const old = bySlug.get(artist.slug);
        const required = needsContext(name, artist) || name !== artist.canonicalName;
        bySlug.set(artist.slug, {name, slug: artist.slug, canonicalName: artist.canonicalName, ambiguityClass: artist.ambiguityClass, contextual: old ? old.contextual && required : required});
      }
    }
    // Include the hidden/ambiguous-name blocker in the matcher so shorter substrings never win.
    const names = [...owners.keys()].sort((a,b) => b.length-a.length || a.localeCompare(b));
    const pattern = names.length ? new RegExp('(?<![\\p{L}\\p{N}\\p{M}_])(?:'+names.map(escape).join('|')+')(?![\\p{L}\\p{N}\\p{M}_])', 'giu') : null;
    function match(text) {
      if (!pattern || typeof text !== 'string' || text.length > 100000) return [];
      // Do not match raw URLs or e-mail addresses even when plain text.
      const blocked = [...text.matchAll(/(?:https?:\/\/|www\.)\S+|\b[^\s@]+@[^\s@]+\.[^\s@]+/giu)].map(m=>[m.index,m.index+m[0].length]);
      const result = [];
      for (const hit of text.matchAll(pattern)) {
        const start = hit.index, end = start + hit[0].length;
        if (word.test(text[start-1] || '') || word.test(text[end] || '')) continue;
        if (blocked.some(([a,b]) => a < end && b > start)) continue;
        const candidates = owners.get(fold(hit[0]));
        if (!candidates || candidates.size !== 1) continue;
        const record = candidates.values().next().value;
        if (!slugs.has(record.slug) || record.ambiguityClass === 'ambiguous') continue;
        if (record.contextual) {
          // Context must be local and explicit, not just a generic music board.
          const before = text.slice(Math.max(0,start-48), start);
          const after = text.slice(end,end+48);
          if (!/\b(?:the band|the artist|the singer|the musician|album by|record by|concert by|song by|music by|(?:metal|rock|punk|jazz|blues|pop|country|folk|funk|soul|reggae|hip hop)\s+(?:band|pioneers|group|act|singer|musician))\s+$/iu.test(before) &&
              !/^\s*(?:['’]s\s+)?(?:new\s+|latest\s+|debut\s+)?(?:album|discography|concert|tour|setlist|records)\b/iu.test(after)) continue;
          // Common words must also retain at least one uppercase letter.
          if (hit[0] === hit[0].toLocaleLowerCase('en-US')) continue;
        }
        result.push({...record, start, end, text: hit[0]});
      }
      return result;
    }
    return {match, slugs: Object.freeze([...slugs])};
  }
  function isMusicThread(doc) {
    if (!doc.location || !/^\/thread\/\d+(?:\/|$)/.test(doc.location.pathname)) return false;
    return [...doc.querySelectorAll('#navigation-tree a, .nav-tree a')].some(a=>{
      try {if (a.closest('.nav-tree-menu')) return false; const u=new URL(a.href,doc.location.href);return u.hostname==='electriceye.freeforums.net' && /^\/board\/(?:11|4)(?:\/|$)/.test(u.pathname);} catch (_) {return false;}
    });
  }
  function linkMessages(doc, matcher, artistUrl, options = {}) {
    let count = 0;
    // Restrict to actual thread pages on the two verified music boards, fail closed.
    if (!/^\/thread\/\d+(?:\/|$)/.test(doc.location.pathname)) return count;
    const board = isMusicThread(doc);
    if (!board) return count;
    const excluded = 'a, .quote, .signature, .quote_header, blockquote, script, style, textarea, input, button, pre, code, iframe, ins, .adsbygoogle, [contenteditable], [data-ee-artist-link]';
    const limit = Math.min(20, Math.max(0, Number.isInteger(options.maxPerMessage) ? options.maxPerMessage : 8));
    for (const msg of doc.querySelectorAll('.message')) {
      if (msg.closest(excluded) || msg.dataset.eeArtistProcessed === '1') continue;
      msg.dataset.eeArtistProcessed = '1';
      const walker = doc.createTreeWalker(msg, 4), nodes=[];
      while (walker.nextNode()) nodes.push(walker.currentNode);
      const seen = new Set();
      for (const node of nodes) {
        if (seen.size >= limit) break;
        if (!node.parentElement || node.parentElement.closest(excluded)) continue;
        const matches = matcher.match(node.nodeValue || '').filter(m=>!seen.has(m.slug));
        if (!matches.length) continue;
        let last=0;
        const frag=doc.createDocumentFragment();
        for (const m of matches) {
          if (seen.size >= limit) break;
          if (seen.has(m.slug)) continue;
          let url;
          try {url=new URL(artistUrl(m.slug));} catch (_) {continue;}
          if (url.protocol !== 'https:' || url.hostname !== 'archive.electriceyerock.com' || url.username || url.password || url.port || url.pathname !== '/artist/'+encodeURIComponent(m.slug)+'/' || url.search || url.hash) continue;
          frag.append(doc.createTextNode(node.nodeValue.slice(last,m.start)));
          const a=doc.createElement('a'); a.href=url.href; a.textContent=m.text;
          a.dataset.eeArtistLink=m.slug; a.className='ee-forum-artist-link'; a.title='Electric Eye artist index: '+m.canonicalName;
          frag.append(a); last=m.end; seen.add(m.slug); count++;
        }
        if (last) {frag.append(doc.createTextNode(node.nodeValue.slice(last))); node.replaceWith(frag);}
      }
    }
    return count;
  }
  // Pure offline stage 3 preview. No network, no creation of artist records.
  function previewThreads(items, matcher) {
    const records = new Map();
    for (const item of items) {
      if (!item || typeof item.title !== 'string' || typeof item.url !== 'string') continue;
      let u; try {u=new URL(item.url);} catch (_) {continue;}
      if (!['https:','http:'].includes(u.protocol) || u.hostname !== 'electriceye.freeforums.net' || u.username || u.password || u.port) continue;
      const m = /^\/thread\/(\d+)(?:\/[a-z0-9-]+)?\/?$/i.exec(u.pathname);
      if (!m) continue;
      const artistSlugs = [...new Set(matcher.match(item.title).map(x=>x.slug))];
      if (!artistSlugs.length) continue;
      records.set(m[1], {threadId:m[1], title:item.title, url:'https://electriceye.freeforums.net'+u.pathname, artistSlugs, status:'candidate-board-unverified'});
    }
    return [...records.values()];
  }
  return {makeMatcher, isMusicThread, linkMessages, previewThreads};
});
