(function(){
  "use strict";
  var manifest = Object.freeze({"data":"calendar-data.b5e512070b4d38f1.js","sha256":"b5e512070b4d38f1d6a8bf54450992e5e9eeae04c1f2db6e394fdaeeb45b5319","count":2205,"publishedAt":"2026-12-17T18:35:27Z","state":"calendar-state.json","stateSha256":"621c2981b267eef1214de475b6e08cf898029b91fe9f97a48e96b13a93278196","sourceState":"calendar-source-state.json","sourceStateSha256":"7d340f048cdf29d5530d6a49da2adb4b7c4db6024aafd4a6d568c35f24577259"});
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
