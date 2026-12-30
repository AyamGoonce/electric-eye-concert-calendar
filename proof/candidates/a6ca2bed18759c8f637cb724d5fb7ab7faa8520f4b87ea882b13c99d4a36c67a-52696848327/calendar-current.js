(function(){
  "use strict";
  var manifest = Object.freeze({"data":"calendar-data.a6ca2bed18759c8f.js","sha256":"a6ca2bed18759c8f637cb724d5fb7ab7faa8520f4b87ea882b13c99d4a36c67a","count":2156,"publishedAt":"2026-12-30T06:43:11Z","state":"calendar-state.json","stateSha256":"f0fbf9d47a242dcfc168df324e47f66ee253f38f7def48d77167ddc74e33911f","sourceState":"calendar-source-state.json","sourceStateSha256":"e8ed7814a4dab5603315b6a6c24691563e81a2d0d75d0e4c1859f70a87294641"});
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
