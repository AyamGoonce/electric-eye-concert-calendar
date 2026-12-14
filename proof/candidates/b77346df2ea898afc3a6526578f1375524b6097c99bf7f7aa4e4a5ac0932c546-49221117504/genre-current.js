(function(){
  "use strict";
  var manifest = Object.freeze({"data":"genre-data.de7d3141ea6dc980.js","sha256":"de7d3141ea6dc9808f0ba9248789b9bd53a8d34156ae1813d6e27c32492da663","count":247});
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
