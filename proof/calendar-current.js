(function(){
  "use strict";
  var manifest = Object.freeze({"data":"calendar-data.35d8c0db87b0e27f.js","sha256":"35d8c0db87b0e27f999cb27ac8ceea77b098d81e14aab530984da1e935b88af6","count":2124,"publishedAt":"2026-12-13T06:18:03Z","state":"calendar-state.json","stateSha256":"65cb0cd691195c9fc1e409306a5aa4d696102bbb862f105ccc7a6eb6b7e124f9","sourceState":"calendar-source-state.json","sourceStateSha256":"150b5a6f74e4e2f987c0e978d84bba60b1e4769ef2e55657f96d8259d301027e"});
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
