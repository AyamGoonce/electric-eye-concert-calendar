(function(){
  "use strict";
  var manifest = Object.freeze({"data":"calendar-data.eca2f46a08e10bd6.js","sha256":"eca2f46a08e10bd64ca655d59176714928b8e939a84fd76c171012a3b242c458","count":2124,"publishedAt":"2026-12-03T15:51:01Z","state":"calendar-state.json","stateSha256":"d7d85f60f3c04c8b8a9ed6f610160d0fe44abcdaf29fab566db945f884efb4af","sourceState":"calendar-source-state.json","sourceStateSha256":"f2d4f3de5b2b29e3e672d0e4929a749205bdeb1afdc5ef0b055c5b228d046f2e"});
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
