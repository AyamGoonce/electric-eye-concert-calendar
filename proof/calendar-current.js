(function(){
  "use strict";
  var manifest = Object.freeze({"data":"calendar-data.741fd7154f6a7008.js","sha256":"741fd7154f6a70081f6d5e4d420f0ce0c98ffcd009ae67c034c1f4b0ed04332c","count":2118,"publishedAt":"2026-12-08T22:49:07Z","state":"calendar-state.json","stateSha256":"10ae1c1e2fe68d35c23b498cdc12a9d962045d5c974ab45862ce8deed1f1e428","sourceState":"calendar-source-state.json","sourceStateSha256":"81a16863fe56993a9616f21487644be9c22e8bfb44f15589cf3a4529ae4a76c0"});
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
