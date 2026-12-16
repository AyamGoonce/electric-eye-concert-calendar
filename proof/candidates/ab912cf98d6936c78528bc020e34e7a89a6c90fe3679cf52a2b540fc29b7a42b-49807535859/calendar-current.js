(function(){
  "use strict";
  var manifest = Object.freeze({"data":"calendar-data.ab912cf98d6936c7.js","sha256":"ab912cf98d6936c78528bc020e34e7a89a6c90fe3679cf52a2b540fc29b7a42b","count":2170,"publishedAt":"2026-12-16T13:27:23Z","state":"calendar-state.json","stateSha256":"c41cb8ddaeed7ff0b7372d33319d2bb58094b64e4f2a9ebbe1245778db0ccc99","sourceState":"calendar-source-state.json","sourceStateSha256":"c43531a3df38297ebe95330dd4321c10fdc9e90e268a9271b5050dddc0e6ef6b"});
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
