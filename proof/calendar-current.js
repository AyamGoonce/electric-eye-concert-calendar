(function(){
  "use strict";
  var manifest = Object.freeze({"data":"calendar-data.091a3dafd7d4970e.js","sha256":"091a3dafd7d4970e76e4039a958b8aba2d5b3885a7af14010c0ef26417dbd419","count":2163,"publishedAt":"2026-12-31T17:06:50Z","state":"calendar-state.json","stateSha256":"ef642b9871277410d9ce61f4433d42f2b03eee0eec93b323cae9c09387cca141","sourceState":"calendar-source-state.json","sourceStateSha256":"b3b56b9f9aa1cab616fa575b375382a4d49b06c6148aec3459e7aec6a5f4dd1b"});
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
