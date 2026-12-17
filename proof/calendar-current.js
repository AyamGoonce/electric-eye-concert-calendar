(function(){
  "use strict";
  var manifest = Object.freeze({"data":"calendar-data.7805f297b2ee75d3.js","sha256":"7805f297b2ee75d37cb3f60b0f798ebf21549327d0d5d8ced002e5461834cf24","count":2196,"publishedAt":"2026-12-17T12:28:34Z","state":"calendar-state.json","stateSha256":"62f41020864ad5d2ebc383c6a60039f4de63276b2dbc9b5d1e2059b0ed9611a5","sourceState":"calendar-source-state.json","sourceStateSha256":"aebd9d01a6c471111013bd60b75a24d235bc37b561b73c36390e38be5ac738be"});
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
