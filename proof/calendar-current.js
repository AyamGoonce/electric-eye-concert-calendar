(function(){
  "use strict";
  var manifest = Object.freeze({"data":"calendar-data.200c83909f3421cb.js","sha256":"200c83909f3421cb39f05c04c2409fcabf8847f6bde001204a6abcf679cacf02","count":2154,"publishedAt":"2026-12-12T00:01:04Z","state":"calendar-state.json","stateSha256":"56a8a615a779b9075b9bc87bffc6141a6e7ef2e72f8cdfc4a4bc1e2327e91180","sourceState":"calendar-source-state.json","sourceStateSha256":"de96853dc9fcd9ab4737b59b7d8582635bce3527d909192ee2927be25192d54d"});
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
