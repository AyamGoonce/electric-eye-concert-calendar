(function(){
  "use strict";
  var manifest = Object.freeze({"data":"calendar-data.a501700e8d1c2233.js","sha256":"a501700e8d1c22332bb6338b9f53c3ed9c04c1b3b8d3f8de26678a09e458c23f","count":2087,"publishedAt":"2026-11-28T23:44:18Z","state":"calendar-state.json","stateSha256":"5066d6cf4983bbb471e33bc59929b0d03c59a85ed6198b1d3e130974f27a793d","sourceState":"calendar-source-state.json","sourceStateSha256":"f64c0a6d48541d2a0aea5a4df9de3d0141771eeae1cb61069779c5939a5c6438"});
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
