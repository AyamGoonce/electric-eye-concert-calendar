(function(){
  "use strict";
  var manifest = Object.freeze({"data":"calendar-data.6695975792c33035.js","sha256":"6695975792c33035445cd63d075369f413281217836549f573c62f2bf7f86b5e","count":2162,"publishedAt":"2026-12-11T05:56:49Z","state":"calendar-state.json","stateSha256":"08badc5b9e8a03228e78c035e9deefc2431da6b2fae90e6f3d9391f9e1fe3a15","sourceState":"calendar-source-state.json","sourceStateSha256":"9c3d87690c4538d443420f64a647e0183374267d12a7236d3410c22159b962d2"});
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
