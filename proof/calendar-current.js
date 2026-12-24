(function(){
  "use strict";
  var manifest = Object.freeze({"data":"calendar-data.3453c47673454b14.js","sha256":"3453c47673454b14333e0b1d5a9b265286302cb288cd6b897416dd32d8fc2baf","count":2177,"publishedAt":"2026-12-24T10:36:27Z","state":"calendar-state.json","stateSha256":"08a28e7cbbfb235dbae77c52930290e70ae7ca73a6aee9fd8097be34136d8040","sourceState":"calendar-source-state.json","sourceStateSha256":"b3db5d9b3a08dddc2e9a45c0c6bb5b66d635600db1cfbf506dcdd38b094eade7"});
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
