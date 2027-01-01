/* Paste AFTER bridge.js in the ProBoards board-specific Javascript footer.
   Preview only: deployment requires checking desktop/mobile DOM and CORS. */
(function () {
  'use strict';
  // Switch to the compact dictionary only after its independent publisher is enabled.
  const sourceUrl = 'https://ayamgoonce.github.io/electric-eye-concert-calendar/proof/artist-index.json';
  const compactUrl = 'https://raw.githubusercontent.com/AyamGoonce/electric-eye-concert-calendar/forum-bridge-public/dictionary.json';
  const useCompact = false; // preview default; no request to a yet-unpublished feed
  const config = {maxPerMessage:8};
  if (window.ElectricEyeForumLinksDisabled === true) return;
  const route = slug => 'https://www.electriceyerock.com/artist/' + encodeURIComponent(slug) + '/';
  async function start() {
    if (!window.ElectricEyeForumBridge || !window.ElectricEyeForumBridge.isMusicThread(document)) return;
    const controller = new AbortController();
    const timeout = setTimeout(()=>controller.abort(), 8000);
    try {
      async function load(url) {
        const response = await fetch(url, {credentials:'omit', signal:controller.signal, cache:'default'});
        if (!response.ok) throw new Error('Artist index unavailable');
        return response.json();
      }
      let index;
      if (useCompact) {
        try {
          const candidate = await load(compactUrl);
          const age = Date.now() - Date.parse(candidate.sourceGeneratedAt);
          if (candidate.format==='ee-forum-dictionary' && candidate.schemaVersion===1 &&
              Number.isFinite(age) && age>=0 && age<=72*86400000) index=candidate;
        } catch (_) { /* Fall back to the authoritative public index. */ }
      }
      if (!index) index=await load(sourceUrl);
      const matcher = window.ElectricEyeForumBridge.makeMatcher(index);
      window.ElectricEyeForumBridge.linkMessages(document,matcher,route,config);
    } catch (_) { /* Fail open: keep the original forum unchanged. */ }
    finally {clearTimeout(timeout);}
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded',start,{once:true});
  else start();
})();
