/* Paste AFTER bridge.js in the ProBoards board-specific Javascript footer.
   Preview only: deployment requires checking desktop/mobile DOM and CORS. */
(function () {
  'use strict';
  const dataUrl = 'https://ayamgoonce.github.io/electric-eye-concert-calendar/proof/artist-index.json';
  const route = slug => 'https://www.electriceyerock.com/artist/' + encodeURIComponent(slug) + '/';
  async function start() {
    if (!/^\/thread\/\d+(?:\/|$)/.test(location.pathname)) return;
    if (![...document.querySelectorAll('#navigation-tree a, .nav-tree a')].some(a=>/^\/board\/(?:11|4)(?:\/|$)/.test(new URL(a.href,location.href).pathname))) return;
    if (!window.ElectricEyeForumBridge) return;
    const controller = new AbortController();
    const timeout = setTimeout(()=>controller.abort(), 8000);
    try {
      const response = await fetch(dataUrl, {credentials:'omit', signal:controller.signal, cache:'default'});
      if (!response.ok) return;
      const index = await response.json();
      const matcher = window.ElectricEyeForumBridge.makeMatcher(index);
      window.ElectricEyeForumBridge.linkMessages(document,matcher,route);
    } catch (_) { /* Fail open: keep the original forum unchanged. */ }
    finally {clearTimeout(timeout);}
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded',start,{once:true});
  else start();
})();
