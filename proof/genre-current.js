(function(){
  "use strict";
  var manifest = Object.freeze({"data":"genre-data.0b79bd6e48575a80.js","sha256":"0b79bd6e48575a802f05b1127530b8f0bff6e35312155e5ad8c8871a309268d3","count":244});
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
