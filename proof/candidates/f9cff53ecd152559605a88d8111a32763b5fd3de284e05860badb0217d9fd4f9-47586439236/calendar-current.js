(function(){
  "use strict";
  var manifest = Object.freeze({"data":"calendar-data.f9cff53ecd152559.js","sha256":"f9cff53ecd152559605a88d8111a32763b5fd3de284e05860badb0217d9fd4f9","count":2091,"publishedAt":"2026-12-06T00:12:12Z","state":"calendar-state.json","stateSha256":"68dccd58e88f1a1cc790c3de6c144b1bffb0e1065e3fcdc5b8aaad3e5271467c","sourceState":"calendar-source-state.json","sourceStateSha256":"7ba944eef3e9e3b316cbe14e2daa868220cb8b94f138a426eac4f8a40f2076ff"});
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
