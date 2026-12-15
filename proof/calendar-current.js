(function(){
  "use strict";
  var manifest = Object.freeze({"data":"calendar-data.e3d6e9a48782e31b.js","sha256":"e3d6e9a48782e31b5563c54f88a06ff63530a6abd6a2d66c17b3173da993177f","count":2161,"publishedAt":"2026-12-15T19:06:57Z","state":"calendar-state.json","stateSha256":"dcde63f1b0e474a92d2127c497a0865b039b8721b4c11a90db60c66c8404cb45","sourceState":"calendar-source-state.json","sourceStateSha256":"024df669642442807ddd33e781d06da175ae2ed954fb48b63c42500c15594ab0"});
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
