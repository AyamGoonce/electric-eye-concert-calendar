(function(){
  "use strict";
  var manifest = Object.freeze({"data":"genre-data.f77a52e560388b83.js","sha256":"f77a52e560388b83c193ddd1030aa59ca2f8123d8de9c74dc4c7e9e5d60ed32c","count":274});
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
