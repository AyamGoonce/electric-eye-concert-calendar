(function(){
  "use strict";
  var manifest = Object.freeze({"data":"calendar-data.cfc4c9814e2a4fe1.js","sha256":"cfc4c9814e2a4fe12880f3577d70847f00ca983a1273701e402b13b7b143b61b","count":2191,"publishedAt":"2026-12-17T06:09:19Z","state":"calendar-state.json","stateSha256":"fe2511e5f67bfb4ccf294e7f72c9b671d0accf84b945f976707c71ba226f5f91","sourceState":"calendar-source-state.json","sourceStateSha256":"596434290892b96515c569c7baf1f3dbfa453cac88f3dfed571aec3c0ff52f9a"});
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
