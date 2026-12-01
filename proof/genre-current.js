(function(){
  "use strict";
  var manifest = Object.freeze({"data":"genre-data.7aef12d5b7e9fdf0.js","sha256":"7aef12d5b7e9fdf0282b64aa79dbea46bc7d8f81a3736e13a2f39cbb2789d7b5","count":244});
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
