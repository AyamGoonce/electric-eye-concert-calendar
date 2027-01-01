/* Paste AFTER bridge.js in the ProBoards board-specific Javascript footer.
   Preview only: no forum ingestion or forum-data transmission. */
(function () {
  'use strict';
  const sources = [
    'https://ayamgoonce.github.io/electric-eye-concert-calendar/proof/artist-index.json',
    'https://raw.githubusercontent.com/AyamGoonce/electric-eye-concert-calendar/gh-pages/proof/artist-index.json'
  ];
  const compactUrl = 'https://raw.githubusercontent.com/AyamGoonce/electric-eye-concert-calendar/forum-bridge-public/dictionary.json';
  const useCompact = false; // preview default; enable only after compact publisher is ready
  if (useCompact) sources.unshift(compactUrl);
  const config = {maxPerMessage:8};
  const route = slug => 'https://archive.electriceyerock.com/artist/' + encodeURIComponent(slug) + '/';
  const status = value => document.documentElement.setAttribute('data-ee-forum-bridge',value);
  let started=false;
  async function start() {
    if (started) return;
    started=true;
    if (window.ElectricEyeForumLinksDisabled === true) {status('disabled');return;}
    const bridge=window.ElectricEyeForumBridge;
    if (!bridge) {status('bridge-missing');return;}
    if (!bridge.isMusicThread(document)) {status('not-music-thread');return;}
    if (!document.querySelector('.message')) {status('no-messages');return;}
    let matcher;
    for (let i=0;i<sources.length;i++) {
      status('loading-index-'+(i+1));
      const controller = new AbortController();
      const timeout = setTimeout(()=>controller.abort(), 20000);
      try {
        const response=await fetch(sources[i],{credentials:'omit',signal:controller.signal,cache:'default'});
        if (!response.ok) throw new Error('HTTP '+response.status);
        const candidate=await response.json();
        if (sources[i]===compactUrl) {
          const age=Date.now()-Date.parse(candidate.sourceGeneratedAt);
          if (candidate.format!=='ee-forum-dictionary' || candidate.schemaVersion!==1 ||
              !Number.isFinite(age) || age<0 || age>72*86400000) throw new Error('Compact dictionary unavailable or stale');
        }
        matcher=bridge.makeMatcher(candidate);
        break;
      } catch (error) {
        console.warn('[Electric Eye Forum Bridge] Index source '+(i+1)+' unavailable:',error.name,error.message);
      } finally {clearTimeout(timeout);}
    }
    if (!matcher) {status('index-unavailable');return;}
    try {
      const count=bridge.linkMessages(document,matcher,route,config);
      status('linked-'+count);
    } catch (error) {
      status('linking-error');
      console.warn('[Electric Eye Forum Bridge] Linking failed:',error.name,error.message);
    }
  }
  status('installed');
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded',start,{once:true});
  else start();
})();
