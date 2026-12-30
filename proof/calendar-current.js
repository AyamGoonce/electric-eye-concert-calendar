(function(){
  "use strict";
  var manifest = Object.freeze({"data":"calendar-data.2cfe7a987d1ab66e.js","sha256":"2cfe7a987d1ab66e58c9195a81df26afb07897eca94680290ca874f7ac127960","count":2156,"publishedAt":"2026-12-30T10:52:26Z","state":"calendar-state.json","stateSha256":"b178c9e0249a7a55002bf4a6b28778f4fa3be04696a46d0b266357206d88e82f","sourceState":"calendar-source-state.json","sourceStateSha256":"5843c0a1d9e2aef6572bb5744b7de972a5dc7a157e7669d027f320efef7cd368"});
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
