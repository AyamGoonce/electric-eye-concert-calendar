(function(){
  "use strict";
  var manifest = Object.freeze({"data":"calendar-data.aa629357a8097390.js","sha256":"aa629357a809739031d49126caf04960a1153655f14347f4b752da2a7c991ffe","count":2187,"publishedAt":"2026-12-19T05:23:29Z","state":"calendar-state.json","stateSha256":"a1db9048930879b4ab8d1dc04a3e5ceba202fea492eb23da40bce909285b9b04","sourceState":"calendar-source-state.json","sourceStateSha256":"d10b04fa9c7f8e50f9dcd7bda0272743bd82042667392206cd02ffc80b334438"});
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
