(function(){
  "use strict";
  var manifest = Object.freeze({"data":"calendar-data.55f3264f35d5ebf1.js","sha256":"55f3264f35d5ebf1f2a39c0002b342889804bcf83e0377732558144667c244b4","count":2139,"publishedAt":"2026-12-09T14:21:22Z","state":"calendar-state.json","stateSha256":"6e71f1be7398b86762bb73f220fe52a1ccfb08d08acd3bd7266e26190e2d0c52","sourceState":"calendar-source-state.json","sourceStateSha256":"97888c38adaa745dbda39238b76a7a7bd6aa425d84b18fa29c3c01c6c1f7dcf3"});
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
