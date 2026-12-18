(function(){
  "use strict";
  var manifest = Object.freeze({"data":"calendar-data.38b21b779a8b66e0.js","sha256":"38b21b779a8b66e027930509a40bf4edc64a8842b453b70d70a15f86ce7a817d","count":2207,"publishedAt":"2026-12-18T17:45:24Z","state":"calendar-state.json","stateSha256":"524d3986c66b19547ad7b30293e7e161d859f8b79c01ab944b75f4340bb877c0","sourceState":"calendar-source-state.json","sourceStateSha256":"306b6605090f8ad9134ca38cf6280ca2604436377a46e3e2b1d40d5a65d1fb1b"});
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
