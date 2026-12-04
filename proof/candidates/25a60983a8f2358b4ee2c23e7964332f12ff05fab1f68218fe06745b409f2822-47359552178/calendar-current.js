(function(){
  "use strict";
  var manifest = Object.freeze({"data":"calendar-data.25a60983a8f2358b.js","sha256":"25a60983a8f2358b4ee2c23e7964332f12ff05fab1f68218fe06745b409f2822","count":2145,"publishedAt":"2026-12-04T14:58:29Z","state":"calendar-state.json","stateSha256":"e033ae3a1b1fd6425d1d3c022e4167a504c3b22500d0da23b2280c1aa85a3120","sourceState":"calendar-source-state.json","sourceStateSha256":"f544c90d61567287f6fb8532d9ac1e2c3557769fa83aa3e3005a027457a41ef3"});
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
