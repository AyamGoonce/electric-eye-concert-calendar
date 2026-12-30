(function(){
  "use strict";
  var manifest = Object.freeze({"data":"calendar-data.0fed5db9fd4c64c9.js","sha256":"0fed5db9fd4c64c96bb8b5a8881bfabd9b3ff7aef20bc8e65a739517f182a6fd","count":2155,"publishedAt":"2026-12-30T00:00:11Z","state":"calendar-state.json","stateSha256":"235d314538dfbf70f2629744d0ea5b884dc0a495d17557f70405e4aeda744dd3","sourceState":"calendar-source-state.json","sourceStateSha256":"ed4a2e20058f8fb1c2ad65f07ca95b576b8269f047faf942cffe7af40f7f2d91"});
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
