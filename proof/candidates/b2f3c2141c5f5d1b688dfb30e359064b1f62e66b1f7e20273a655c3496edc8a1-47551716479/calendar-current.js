(function(){
  "use strict";
  var manifest = Object.freeze({"data":"calendar-data.b2f3c2141c5f5d1b.js","sha256":"b2f3c2141c5f5d1b688dfb30e359064b1f62e66b1f7e20273a655c3496edc8a1","count":2119,"publishedAt":"2026-12-05T18:07:05Z","state":"calendar-state.json","stateSha256":"c79631ccfd6468fa725637a23d8795814770ed64a9c9813725237f28c10f5242","sourceState":"calendar-source-state.json","sourceStateSha256":"1b73b265351ada81b95a12ec674d74c8cbb6247db5e1bf6cf1da5c376fc3f2a2"});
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
