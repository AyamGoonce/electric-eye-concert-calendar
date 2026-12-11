(function(){
  "use strict";
  var manifest = Object.freeze({"data":"genre-data.5ef48b888e4f8a52.js","sha256":"5ef48b888e4f8a52adb03f9524dfee95f1e8e84e13f61983b5dadfcfdeda8af3","count":247});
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
