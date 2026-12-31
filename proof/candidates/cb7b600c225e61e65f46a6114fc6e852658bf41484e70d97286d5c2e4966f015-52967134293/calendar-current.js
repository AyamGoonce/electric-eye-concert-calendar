(function(){
  "use strict";
  var manifest = Object.freeze({"data":"calendar-data.cb7b600c225e61e6.js","sha256":"cb7b600c225e61e65f46a6114fc6e852658bf41484e70d97286d5c2e4966f015","count":2161,"publishedAt":"2026-12-31T12:46:21Z","state":"calendar-state.json","stateSha256":"2f8c9b0a665ac21d4990bd528c677614eb9890841c311fd934f74f1a18342505","sourceState":"calendar-source-state.json","sourceStateSha256":"27018339f4c2307e95c92931697cfe3312c3178e055f6f9506397a793ce47fb6"});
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
