(function(){
  "use strict";
  var manifest = Object.freeze({"data":"genre-data.0c7d984a6918e459.js","sha256":"0c7d984a6918e4592ee4e177f641bbeeafdf7b5fc2c37dfca9840bc84ee868d3","count":249});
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
