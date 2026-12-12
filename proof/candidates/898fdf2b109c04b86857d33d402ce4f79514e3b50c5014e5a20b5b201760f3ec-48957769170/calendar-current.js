(function(){
  "use strict";
  var manifest = Object.freeze({"data":"calendar-data.898fdf2b109c04b8.js","sha256":"898fdf2b109c04b86857d33d402ce4f79514e3b50c5014e5a20b5b201760f3ec","count":2155,"publishedAt":"2026-12-12T09:28:14Z","state":"calendar-state.json","stateSha256":"cf945e6653da38e8c577bf9423e12a957f052b487da0e3bac2f816303348ffc5","sourceState":"calendar-source-state.json","sourceStateSha256":"1fcabfaaf5978c5eec50107d0cb13ace246df48f5ce808072ea6b7ce819175eb"});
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
