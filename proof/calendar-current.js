(function(){
  "use strict";
  var manifest = Object.freeze({"data":"calendar-data.9f44c5fb2807a27f.js","sha256":"9f44c5fb2807a27fd0f4d0ab5b6409de3c8b3b0f9698961bec35710744d2cf7b","count":2163,"publishedAt":"2026-12-29T23:35:48Z","state":"calendar-state.json","stateSha256":"7fe2d67e080fdceb8ef088fe10890c4cf277d033845f4d727b44417eb5a34419","sourceState":"calendar-source-state.json","sourceStateSha256":"68e5be6800cf7ac11e56e472e9115a0fc894666595e32a22b3dce1e9a5d6f284"});
  var currentSource = document.currentScript && document.currentScript.src;
  window.ElectricEyeConcertManifest = manifest;
  document.dispatchEvent(new CustomEvent("ee:concert-manifest-ready", {detail:manifest}));
  var script = document.createElement("script");
  script.src = new URL(manifest.data, currentSource || window.location.href).href;
  script.onerror = function(){
    document.dispatchEvent(new CustomEvent("ee:concert-data-error", {detail:{reason:"data asset unavailable"}}));
  };
  document.head.appendChild(script);
}());
