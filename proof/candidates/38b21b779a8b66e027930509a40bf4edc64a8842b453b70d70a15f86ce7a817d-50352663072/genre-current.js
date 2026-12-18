(function(){
  "use strict";
  var manifest = Object.freeze({"data":"genre-data.5caee9299f9458e2.js","sha256":"5caee9299f9458e216183c402a0317e757ca3c66eb63f658ae7ce565e98bfef6","count":275});
  var currentSource = document.currentScript && document.currentScript.src;
  window.ElectricEyeGenreManifest = manifest;
  document.dispatchEvent(new CustomEvent("ee:genre-manifest-ready", {detail:manifest}));
  var script = document.createElement("script");
  script.src = new URL(manifest.data, currentSource || window.location.href).href;
  script.onerror = function(){
    document.dispatchEvent(new CustomEvent("ee:genre-data-error", {detail:{reason:"genre data unavailable"}}));
  };
  document.head.appendChild(script);
}());
