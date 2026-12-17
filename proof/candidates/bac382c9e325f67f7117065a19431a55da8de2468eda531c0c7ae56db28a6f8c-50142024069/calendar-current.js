(function(){
  "use strict";
  var manifest = Object.freeze({"data":"calendar-data.bac382c9e325f67f.js","sha256":"bac382c9e325f67f7117065a19431a55da8de2468eda531c0c7ae56db28a6f8c","count":2198,"publishedAt":"2026-12-17T19:46:45Z","state":"calendar-state.json","stateSha256":"b286360f6fa7df06206edf15b08ced8a50c4ab07864e82d9dbad6a8debf176f1","sourceState":"calendar-source-state.json","sourceStateSha256":"47c02ac73d540cf520326f5a78896e9b64d4eb16fb34292d85968839f4412b8c"});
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
