(function(){
  "use strict";
  var manifest = Object.freeze({"data":"calendar-data.4b802203eae339a0.js","sha256":"4b802203eae339a0c73cd8eecb384af760e59e189e38ad18fbd6042e0c2a40df","count":2049,"publishedAt":"2026-11-30T00:24:29Z","state":"calendar-state.json","stateSha256":"7960c2c1dfe0763bbc92f7e9b0db23e78b00cb7332d9aadb64e6bb219396bac9","sourceState":"calendar-source-state.json","sourceStateSha256":"e6d7d7c93da73f9297bb8a4dc260453e4462689bd1fc6aa1a2d45c303663025a"});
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
