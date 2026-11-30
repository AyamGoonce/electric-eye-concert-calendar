(function(){
  "use strict";
  var manifest = Object.freeze({"data":"calendar-data.c2db907f87650487.js","sha256":"c2db907f876504879449ed1105c83a91c3a2619501f1b5e967e8ef52d0753a76","count":2072,"publishedAt":"2026-11-30T13:53:44Z","state":"calendar-state.json","stateSha256":"48a72ac043db28e8ceb257f86e66be29f692d31de5711b6abf3a7d1a3bdbca23","sourceState":"calendar-source-state.json","sourceStateSha256":"e4d8b4cd8a0ada9c412799905e2d36e170a897bf746186ee6700fb99dc398b58"});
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
