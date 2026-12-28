(function(){
  "use strict";
  var manifest = Object.freeze({"data":"calendar-data.e3fb047d1f650723.js","sha256":"e3fb047d1f6507232cc3ad1fd6ce899f2a00f0eea1a8f71418e32be3a8fe10e0","count":2171,"publishedAt":"2026-12-28T00:38:32Z","state":"calendar-state.json","stateSha256":"4d6a2d5cbdb04ef13a19e9dc267dbeea369af7450dee4f910d0daa9378890e78","sourceState":"calendar-source-state.json","sourceStateSha256":"5bb0e40c5d201fa8fe5e4b9c6c9a08da1e49a3abbdc81d4e5ac1f8974a88471a"});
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
