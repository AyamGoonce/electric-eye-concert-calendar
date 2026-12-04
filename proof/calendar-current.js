(function(){
  "use strict";
  var manifest = Object.freeze({"data":"calendar-data.fa0d681cced557d4.js","sha256":"fa0d681cced557d4a7d39c7ed21a1ff44aae9c9dd3763520e1edf93076fae51b","count":2117,"publishedAt":"2026-12-04T13:01:00Z","state":"calendar-state.json","stateSha256":"3f6d30900501a32fc612539001a4e0b3ccb7c2db27102174c3d166bcfc875468","sourceState":"calendar-source-state.json","sourceStateSha256":"0ed5fdd8507b1ea909b536ca54d1152e27a53640ddb9c5bdef42fcc3a9f4d18e"});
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
