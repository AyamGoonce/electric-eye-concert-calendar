(function(){
  "use strict";
  var manifest = Object.freeze({"data":"calendar-data.7a7adb45643ce83e.js","sha256":"7a7adb45643ce83e2a6ac25f815dc5cfe428fe2f024dd872b147167556eb8135","count":2178,"publishedAt":"2026-12-27T13:33:45Z","state":"calendar-state.json","stateSha256":"83f09de0dbce7f41376865b4e959339752a61d08d32230a2fbb10f0fa4c575cc","sourceState":"calendar-source-state.json","sourceStateSha256":"6e410d1b31de94195620183db1ed91232b352b034db3d47ec347f5df8ec7ab73"});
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
