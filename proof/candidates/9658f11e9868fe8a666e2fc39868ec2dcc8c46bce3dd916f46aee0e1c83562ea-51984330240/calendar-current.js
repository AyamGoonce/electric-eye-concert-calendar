(function(){
  "use strict";
  var manifest = Object.freeze({"data":"calendar-data.9658f11e9868fe8a.js","sha256":"9658f11e9868fe8a666e2fc39868ec2dcc8c46bce3dd916f46aee0e1c83562ea","count":2185,"publishedAt":"2026-12-26T18:01:33Z","state":"calendar-state.json","stateSha256":"9bba339f203fabec10abea0800c0221538b227d842b4029409331fbc92318aeb","sourceState":"calendar-source-state.json","sourceStateSha256":"fcadb9b2b3c1631eec78f5affe874c5b689ce74313c0f250dcb26d78ce010a52"});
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
