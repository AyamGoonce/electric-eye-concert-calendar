(function(){
  "use strict";
  var manifest = Object.freeze({"data":"calendar-data.4d54b988c24abde6.js","sha256":"4d54b988c24abde66e74b65932557afc8c3921edaf61e8254032e51116b43716","count":2114,"publishedAt":"2026-12-01T18:23:47Z","state":"calendar-state.json","stateSha256":"11b7973bfa27b60c9fa16b6426f2c6547bc653965a6ea98fdec5a7115981e441","sourceState":"calendar-source-state.json","sourceStateSha256":"2b0de5865191edaa2ab8ac96f1e21fb6b7894a50090834bac787fcb0e36cb792"});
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
