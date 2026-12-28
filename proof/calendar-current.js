(function(){
  "use strict";
  var manifest = Object.freeze({"data":"calendar-data.334271611a6030be.js","sha256":"334271611a6030be79e9027f88977a2bad8a3c0704ff3dea5190ca057cfaad23","count":2171,"publishedAt":"2026-12-28T01:39:45Z","state":"calendar-state.json","stateSha256":"1592796aefe3026b939dde680adbcafb2d1d600031caa7a833799755038a3df6","sourceState":"calendar-source-state.json","sourceStateSha256":"096114845ef90dd20809e60000e3c13f4d8ddf7471fed28fa03cf0fb3eebc296"});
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
