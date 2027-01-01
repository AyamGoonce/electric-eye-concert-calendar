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
    // Post-only optional initial article. All registered names (including
    // hidden aliases) participate in collision detection. A real registered
    // spelling takes precedence over an inferred shortened spelling.
    const shortOwners=new Map();
    for (const [name,bySlug] of owners) {
      if (!/^the\s+/u.test(name)) continue;
      const key=name.replace(/^the\s+/u,'');
      if (key.length<2 || /^(?:the|an|and|of|to)$/u.test(key)) continue;
      if (!shortOwners.has(key)) shortOwners.set(key,new Map());
      const target=shortOwners.get(key);
      for (const [slug,record] of bySlug) {
        const short=record.name.replace(/^the\s+/iu,'');
        const titlecaseSafe=record.name===record.canonicalName &&
          !needsContext(record.name,record) && !needsContext(short,record) && /\s/u.test(short);
        const old=target.get(slug);
        if (!old || titlecaseSafe) target.set(slug,{...record,name:short,contextual:true,articleless:true,titlecaseSafe});
      }
    }
    const postOwners=new Map(shortOwners);
    for (const [key,bySlug] of owners) postOwners.set(key,bySlug);
    // Include hidden/ambiguous owners so shorter substrings never win.
    function compile(map) {
      const names=[...map.keys()].sort((a,b)=>b.length-a.length||a.localeCompare(b));
      return names.length ? new RegExp('(?<![\\p{L}\\p{N}\\p{M}_])(?:'+names.map(escape).join('|')+')(?![\\p{L}\\p{N}\\p{M}_])','giu') : null;
    }
    const pattern=compile(owners),postPattern=compile(postOwners);
    function match(text) {return matchText(text,false);}
    function matchText(text,post) {
      const regex=post?postPattern:pattern, lookup=post?postOwners:owners;
      if (!regex || typeof text !== 'string' || text.length > 100000) return [];
      // Do not match raw URLs or e-mail addresses even when plain text.
      const blocked = [...text.matchAll(/(?:https?:\/\/|www\.)\S+|\b[^\s@]+@[^\s@]+\.[^\s@]+/giu)].map(m=>[m.index,m.index+m[0].length]);
      const result = [];
      for (const hit of text.matchAll(regex)) {
        const start = hit.index, end = start + hit[0].length;
        if (word.test(text[start-1] || '') || word.test(text[end] || '')) continue;
        if (blocked.some(([a,b]) => a < end && b > start)) continue;
        const candidates = lookup.get(fold(hit[0]));
        if (!candidates || candidates.size !== 1) continue;
        const record = candidates.values().next().value;
        if (!slugs.has(record.slug) || record.ambiguityClass === 'ambiguous') continue;
        if (record.contextual && !(record.articleless && record.titlecaseSafe && hit[0]===record.name)) {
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
    // Treat "and" and "&" as equivalent only in complete performer fields.
    // Keep all owners (including hidden ones) so normalization never chooses
    // between different identities. Free-text and RSS matching stay unchanged.
    const normalizeBilling = name=>fold(name).replace(/\s+(?:and|&)\s+/gu,' & ');
    const billingOwners=new Map();
    for (const [name,bySlug] of postOwners) {
      const key=normalizeBilling(name);
      if (!/ & /u.test(key)) continue;
      if (!billingOwners.has(key)) billingOwners.set(key,new Map());
      const target=billingOwners.get(key);
      for (const [slug,record] of bySlug) target.set(slug,{...record,contextual:true});
    }
    const performerOwners=name=>postOwners.get(fold(name)) || billingOwners.get(normalizeBilling(name));
    // Exact performer fields, not free-text substring matching. This is post-only:
    // RSS/title matching deliberately retains its original, stricter behavior.
    function exactPerformer(text, start, end) {
      while (start < end && /\s/u.test(text[start])) start++;
      while (end > start && /\s/u.test(text[end-1])) end--;
      const name=text.slice(start,end), candidates=performerOwners(name);
      if (!candidates || candidates.size!==1) return null;
      const record=candidates.values().next().value;
      if (!slugs.has(record.slug) || record.ambiguityClass==='ambiguous') return null;
      if (record.contextual && name===name.toLocaleLowerCase('en-US')) return null;
      return {...record,start,end,text:name};
    }
    function parseLineup(text,start,end) {
      const hits=[],known=[];
      // Prefer the longest complete indexed billing before treating joiners
      // as lineup separators. A hidden or colliding full-name owner consumes
      // that field without linking, even through conjunction normalization.
      const fields=[];
      let pos=start;
      for (const sep of text.slice(start,end).matchAll(/\+|\s+(?:&|and|\/)\s+/giu)) {
        const end=start+sep.index;
        fields.push({start:pos,end});
        pos=end+sep[0].length;
      }
      fields.push({start:pos,end});
      for (let i=0;i<fields.length;) {
        let best=-1;
        for (let j=i;j<fields.length;j++) {
          const field=text.slice(fields[i].start,fields[j].end).trim();
          if (field.length>120) break; // dictionary keys already have this maximum
          if (performerOwners(field)) best=j;
        }
        if (best>=i) {
          known.push({start:fields[i].start,end:fields[best].end});
          const hit=exactPerformer(text,fields[i].start,fields[best].end);
          if (hit) hits.push(hit);
          i=best+1;
        } else i++;
      }
      return {hits,known};
    }
    function isCalendarDate(value) {
      const fields=value.split(/[/.-]/u), nums=fields.map(Number);
      const valid=(year,month,day)=>{
        if (year<1000 || year>9999 || month<1 || month>12 || day<1) return false;
        return day<=new Date(Date.UTC(year,month,0)).getUTCDate();
      };
      if (fields[0].length===4) return valid(nums[0],nums[1],nums[2]);
      const year=fields[2].length===2 ? 2000+nums[2] : nums[2];
      return valid(year,nums[0],nums[1]) || valid(year,nums[1],nums[0]);
    }
    function trailingDateLineup(text) {
      // "Artist / Support, Venue, City 4/29/26". Require a terminal full
      // numeric date and at least two comma-separated location fields.
      const suffix=/(?:,\s*|\s+)(\d{4}-\d{1,2}-\d{1,2}|\d{1,2}[/.-]\d{1,2}[/.-](?:\d{4}|\d{2}))\s*$/u.exec(text);
      if (!suffix || !isCalendarDate(suffix[1])) return null;
      const prefix=text.slice(0,suffix.index);
      const commas=[...prefix.matchAll(/,/gu)].map(m=>m.index);
      const segments=prefix.split(',');
      let lastEmpty=-1;
      for (let i=1;i<segments.length;i++) if (!segments[i].trim()) lastEmpty=i;
      const candidates=commas.slice(Math.max(0,lastEmpty),-1);
      if (!candidates.length || !prefix.slice(0,candidates[0]).trim()) return null;
      let boundary=candidates[0], parsed=parseLineup(text,0,boundary);
      // A comma inside a complete indexed billing is part of the name, not
      // a venue separator. Advance only on positive whole-name evidence,
      // including hidden/colliding owners; never scan location names as acts.
      for (const candidate of candidates.slice(1)) {
        if (candidate-boundary>120) break;
        const next=parseLineup(text,0,candidate);
        if (next.known.some(s=>s.start<boundary && s.end>boundary)) {
          boundary=candidate;parsed=next;
        }
      }
      return parsed.hits;
    }
    function matchPostLine(text) {
      if (typeof text!=='string' || text.length>100000) return [];
      // A standalone artist/lineup followed by a spaced @ and nonempty venue.
      // Dates can be US/European slash/dot/dash dates or ISO dates.
      const at=/\s+@\s+/u.exec(text);
      if (!at || !text.slice(at.index+at[0].length).trim()) {
        const trailing=trailingDateLineup(text);
        return trailing===null ? matchText(text,true) : trailing;
      }
      const left=text.slice(0,at.index);
      const date=/^\s*(?:\d{4}-\d{1,2}-\d{1,2}|\d{1,2}[/.-]\d{1,2}[/.-](?:\d{4}|\d{2}))(?:\s*[-–—:]\s*|\s+)/u.exec(left);
      const dated=Boolean(date);
      const hits=parseLineup(text,date ? date[0].length : 0,left.length).hits;
      // Undated lines need positive performer evidence; a lone ambiguous word
      // followed by '@' is not enough (e.g. "Fish @ market").
      const strong=hits.some(hit=>!hit.contextual || /\s/u.test(hit.text));
      if (!dated && !strong) return hits.length ? [] : matchText(left,true);
      // The right side is a venue, never a source of artist associations.
      // Unlisted performers, hidden records and homonyms are never invented.
      return hits;
    }
    return {match, matchPostLine, slugs: Object.freeze([...slugs])};
  }
  function isMusicThread(doc) {
    if (!doc.location || !/^\/thread\/\d+(?:\/|$)/.test(doc.location.pathname)) return false;
    return [...doc.querySelectorAll('#navigation-tree a, .nav-tree a')].some(a=>{
      try {if (a.closest('.nav-tree-menu')) return false; const u=new URL(a.href,doc.location.href);return u.hostname==='electriceye.freeforums.net' && /^\/board\/(?:11|4)(?:\/|$)/.test(u.pathname);} catch (_) {return false;}
    });
  }
  function linkMessages(doc, matcher, artistUrl) {
    let count = 0;
    // Restrict to actual thread pages on the two verified music boards, fail closed.
    if (!/^\/thread\/\d+(?:\/|$)/.test(doc.location.pathname)) return count;
    const board = isMusicThread(doc);
    if (!board) return count;
    const excluded = 'a, .quote, .signature, .quote_header, blockquote, script, style, textarea, input, button, pre, code, iframe, ins, .adsbygoogle, [contenteditable], [data-ee-artist-link]';
    for (const msg of doc.querySelectorAll('.message')) {
      if (msg.closest(excluded) || msg.dataset.eeArtistProcessed === '1') continue;
      msg.dataset.eeArtistProcessed = '1';
      // Group real rendered lines across inline markup. BRs, blocks and excluded
      // subtrees separate context; existing anchors contribute visible text only.
      const lines=[];
      let line={text:'',spans:[]};
      function flush() {
        if (line.text) lines.push(line);
        line={text:'',spans:[]};
      }
      function append(node,text) {
        let offset=0;
        for (const part of text.split(/(\r\n|\r|\n)/u)) {
          if (/^[\r\n]+$/u.test(part)) flush();
          else if (part) {
            const start=line.text.length;
            line.text+=part;
            if (node) line.spans.push({node,start,end:line.text.length,offset});
          }
          offset+=part.length;
        }
      }
      const blocks=new Set(['ADDRESS','ARTICLE','ASIDE','BLOCKQUOTE','DIV','DL','DT','DD','FIGURE','H1','H2','H3','H4','H5','H6','HR','LI','OL','P','SECTION','TABLE','TR','TD','TH','UL']);
      function visit(node) {
        if (node.nodeType===3) {append(node,node.nodeValue||'');return;}
        if (node.nodeType!==1) return;
        const tag=node.tagName.toUpperCase();
        if (tag==='BR') {flush();return;}
        if (node!==msg && node.closest(excluded)) {
          if (tag==='A' && !node.closest('.quote, .signature, .quote_header, blockquote, [contenteditable]')) append(null,node.textContent||'');
          else flush();
          return;
        }
        const block=node!==msg && blocks.has(tag);
        if (block) flush();
        for (const child of node.childNodes) visit(child);
        if (block) flush();
      }
      visit(msg);flush();
      const seen = new Set(), pending=new Map();
      for (const entry of lines) {
        for (const m of matcher.matchPostLine(entry.text)) {
          if (seen.has(m.slug)) continue;
          // Do not change formatting or wrap text across existing DOM elements.
          const span=entry.spans.find(s=>s.start<=m.start&&s.end>=m.end);
          if (!span) continue;
          let url;
          try {url=new URL(artistUrl(m.slug));} catch (_) {continue;}
          if (url.protocol !== 'https:' || url.hostname !== 'archive.electriceyerock.com' || url.username || url.password || url.port || url.pathname !== '/artist/'+encodeURIComponent(m.slug)+'/' || url.search || url.hash) continue;
          const node=span.node;
          if (!pending.has(node)) pending.set(node,[]);
          pending.get(node).push({...m,start:span.offset+m.start-span.start,end:span.offset+m.end-span.start,url:url.href});
          seen.add(m.slug);
        }
      }
      for (const [node,matches] of pending) {
        let last=0;
        const frag=doc.createDocumentFragment();
        for (const m of matches) {
          frag.append(doc.createTextNode(node.nodeValue.slice(last,m.start)));
          const a=doc.createElement('a'); a.href=m.url; a.textContent=m.text;
          a.dataset.eeArtistLink=m.slug; a.className='ee-forum-artist-link'; a.title='Electric Eye artist index: '+m.canonicalName;
          frag.append(a);last=m.end;count++;
        }
        frag.append(doc.createTextNode(node.nodeValue.slice(last)));
        node.replaceWith(frag);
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
