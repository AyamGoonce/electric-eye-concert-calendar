(function(){
  "use strict";
  var manifest = Object.freeze({"data":"calendar-data.4eab7cfe253eb770.js","sha256":"4eab7cfe253eb770fb588dc8cdfb2c7275797e9831996f3b4a486ad3e8455963","count":2098,"publishedAt":"2026-12-04T04:28:19Z","state":"calendar-state.json","stateSha256":"d2db58e9ad90b507924cc86254ad23d5f9bc5838aa6209ff5e0b5070b1ff2bf9","sourceState":"calendar-source-state.json","sourceStateSha256":"db3788d3fa550d87918807a841db6766202a28ff292c3f6a0c36ebc5d7031739"});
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
