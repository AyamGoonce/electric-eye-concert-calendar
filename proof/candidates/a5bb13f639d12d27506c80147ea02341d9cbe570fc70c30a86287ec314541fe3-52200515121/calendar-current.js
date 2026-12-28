(function(){
  "use strict";
  var manifest = Object.freeze({"data":"calendar-data.a5bb13f639d12d27.js","sha256":"a5bb13f639d12d27506c80147ea02341d9cbe570fc70c30a86287ec314541fe3","count":2171,"publishedAt":"2026-12-28T01:20:34Z","state":"calendar-state.json","stateSha256":"2fdda36724d86dd52b44d8819e3a926350a75b39162613cae917ded70a25aeea","sourceState":"calendar-source-state.json","sourceStateSha256":"3c53fbd33b2c7b889a324ebcce766bea15c0d67941242d13a8f72d70598e52b0"});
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
