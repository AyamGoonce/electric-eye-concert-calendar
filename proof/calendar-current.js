(function(){
  "use strict";
  var manifest = Object.freeze({"data":"calendar-data.a4e30784e2d340cd.js","sha256":"a4e30784e2d340cdb3466fb0eb1f3731b8eba815bcee75aace3c72221b0a6abf","count":2103,"publishedAt":"2026-12-09T05:52:47Z","state":"calendar-state.json","stateSha256":"6bd73a02730976a2e9f0b38923fbfdfa2fce2c1873a6c53c8e85c89bc32e7067","sourceState":"calendar-source-state.json","sourceStateSha256":"f3f2605afc9c93cb09b69e9b88550378f2d9777ed07110411ea3115f17bfcb72"});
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
