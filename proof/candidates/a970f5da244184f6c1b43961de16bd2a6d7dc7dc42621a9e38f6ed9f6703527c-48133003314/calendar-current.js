(function(){
  "use strict";
  var manifest = Object.freeze({"data":"calendar-data.a970f5da244184f6.js","sha256":"a970f5da244184f6c1b43961de16bd2a6d7dc7dc42621a9e38f6ed9f6703527c","count":2110,"publishedAt":"2026-12-08T18:41:01Z","state":"calendar-state.json","stateSha256":"a64a2ca37a456f3d84d895f363c30610964e057c63c351d850c0d93b327601ed","sourceState":"calendar-source-state.json","sourceStateSha256":"9214449e1c8ba1c53e6f4a90fe10dfa8ddcb1c4d2aca8c14e6bcf2c420a8f60a"});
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
