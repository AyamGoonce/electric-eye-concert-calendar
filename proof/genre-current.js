(function(){
  "use strict";
  var manifest = Object.freeze({"data":"genre-data.4ed225baad4b1c50.js","sha256":"4ed225baad4b1c502fc6729facbbdc264469576ece8b86b6e2cb6934f0a14705","count":275});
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
