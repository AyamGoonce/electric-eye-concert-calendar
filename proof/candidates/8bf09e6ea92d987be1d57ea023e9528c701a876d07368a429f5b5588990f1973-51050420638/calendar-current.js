(function(){
  "use strict";
  var manifest = Object.freeze({"data":"calendar-data.8bf09e6ea92d987b.js","sha256":"8bf09e6ea92d987be1d57ea023e9528c701a876d07368a429f5b5588990f1973","count":2170,"publishedAt":"2026-12-22T12:01:33Z","state":"calendar-state.json","stateSha256":"25bcdfd3895392623f0b641faa06d14430dd4c52202a979d53966422721ec673","sourceState":"calendar-source-state.json","sourceStateSha256":"2d8ccf4d3550b06f13a5c48f943319022f0bd2acaacc1258edc7e8885d5c23be"});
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
