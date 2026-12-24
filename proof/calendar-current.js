(function(){
  "use strict";
  var manifest = Object.freeze({"data":"calendar-data.6e926d35c97de281.js","sha256":"6e926d35c97de281b5cc20d6a356a3db0dd4649a0221089a4bac3a3ddf9dcf32","count":2186,"publishedAt":"2026-12-24T18:54:08Z","state":"calendar-state.json","stateSha256":"ab49a1b222cc5cd9018845d034c5a30dc4b2f48dbafc4a8b794b00706f0b2841","sourceState":"calendar-source-state.json","sourceStateSha256":"9aa25f4c71cae50df4a95a88878a03eeecffa1fe8bc6582d5c8e075ecef28086"});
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
