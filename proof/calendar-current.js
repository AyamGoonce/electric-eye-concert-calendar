(function(){
  "use strict";
  var manifest = Object.freeze({"data":"calendar-data.f39d5164de83a1d0.js","sha256":"f39d5164de83a1d0133b650b27809c5f889b20d6552bee0463fd232f18f7fb50","count":2116,"publishedAt":"2026-12-04T12:33:44Z","state":"calendar-state.json","stateSha256":"cc3ad09850f242a0cdfd1e68d7d0901789fef9d7514c6a529b7b254c7d3efd58","sourceState":"calendar-source-state.json","sourceStateSha256":"6a58155a9594dd445895835c9d216330628bfeff88b702271ed8a9e5cd8218e7"});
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
