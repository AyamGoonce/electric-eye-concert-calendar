(function(){
  "use strict";
  var manifest = Object.freeze({"data":"calendar-data.48de58819a0ee490.js","sha256":"48de58819a0ee490774dfd79fa9d7b51c9e7fff2080146b81bc2c56f0af1d008","count":2182,"publishedAt":"2026-12-10T13:04:44Z","state":"calendar-state.json","stateSha256":"edc93899aa418c4c3e1c3083889edd87f3a007583da0b5f6b3c1e25c164109e7","sourceState":"calendar-source-state.json","sourceStateSha256":"f11cb94598510a15b0cd863a20a8530eaede556436a6c3fc94530f7c50cbcbc6"});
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
