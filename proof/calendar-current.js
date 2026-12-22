(function(){
  "use strict";
  var manifest = Object.freeze({"data":"calendar-data.123c3e05bd1f085b.js","sha256":"123c3e05bd1f085b952cb818cb15944ee089e2138e653c08e66270c1f5123222","count":2177,"publishedAt":"2026-12-22T14:43:40Z","state":"calendar-state.json","stateSha256":"ba777de4eac2323c648a1e72057e0184ab66cb8b0d424b6884bd92552dfb0993","sourceState":"calendar-source-state.json","sourceStateSha256":"b6d5ddd5c8b46d304b6c30575ba23c8a541d96cc14c63757bcfe0307bdea1f10"});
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
