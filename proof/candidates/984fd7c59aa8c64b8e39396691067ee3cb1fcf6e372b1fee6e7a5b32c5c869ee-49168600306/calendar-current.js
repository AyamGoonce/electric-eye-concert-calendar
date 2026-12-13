(function(){
  "use strict";
  var manifest = Object.freeze({"data":"calendar-data.984fd7c59aa8c64b.js","sha256":"984fd7c59aa8c64b8e39396691067ee3cb1fcf6e372b1fee6e7a5b32c5c869ee","count":2116,"publishedAt":"2026-12-13T21:51:10Z","state":"calendar-state.json","stateSha256":"18cd4e48ced95496d7b57bf0f2842bda9808bd7b57c40e3b3d7e211a87377fa5","sourceState":"calendar-source-state.json","sourceStateSha256":"9c7de4f4197826143c1160396bb86eee958ed4c5002cc47ffd345f8e130c6f6b"});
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
