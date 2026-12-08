(function(){
  "use strict";
  var manifest = Object.freeze({"data":"genre-data.2c05502401c9b09f.js","sha256":"2c05502401c9b09fca9bf06ab4700d82b48ff48dcce61d00a76d9217bce2a7d3","count":247});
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
