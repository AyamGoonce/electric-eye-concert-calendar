(function(){
  "use strict";
  var manifest = Object.freeze({"data":"calendar-data.8d915acd4c7513db.js","sha256":"8d915acd4c7513db6432eb35c466425785e851b7cb11c916c7d5c03d47cdc2e1","count":2069,"publishedAt":"2026-12-01T01:21:00Z","state":"calendar-state.json","stateSha256":"3d8fd87fefc664daaace1e1471cbb432eb5793b582dc893371bf4d84eb6c83e5","sourceState":"calendar-source-state.json","sourceStateSha256":"6cea9cdcbdf855fe1c3fcb059d27b2589324a3c87db4898fbe07d9c9fdcc24ad"});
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
