(function(){
  "use strict";
  var manifest = Object.freeze({"data":"calendar-data.d09ec38711d2b5a8.js","sha256":"d09ec38711d2b5a89556851e30f5a0fef6909c8ef598476a7c66926207e30f8d","count":2120,"publishedAt":"2026-12-05T00:51:04Z","state":"calendar-state.json","stateSha256":"57e1a85ca74454f5f73d782644fea8f79f781d0c20de35e0a6066b87e4c386ec","sourceState":"calendar-source-state.json","sourceStateSha256":"57f23d78744b3ad74bfa273b47acad1731d1a6363721047717e8f45ad76f0ec4"});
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
