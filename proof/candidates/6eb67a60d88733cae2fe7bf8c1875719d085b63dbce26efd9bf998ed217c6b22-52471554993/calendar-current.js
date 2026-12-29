(function(){
  "use strict";
  var manifest = Object.freeze({"data":"calendar-data.6eb67a60d88733ca.js","sha256":"6eb67a60d88733cae2fe7bf8c1875719d085b63dbce26efd9bf998ed217c6b22","count":2160,"publishedAt":"2026-12-29T07:20:59Z","state":"calendar-state.json","stateSha256":"cd4c2e02519be2b3c109d9f5a1ac8b19606699c81c6eaea608c0e19740c7c33b","sourceState":"calendar-source-state.json","sourceStateSha256":"e03a237d6babd159eb8fdd6baec42c82b1792851351440fb78b70e883fa1e6aa"});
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
