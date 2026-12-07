(function(){
  "use strict";
  var manifest = Object.freeze({"data":"genre-data.30c1a247e0c3be4d.js","sha256":"30c1a247e0c3be4d0ed1834ae70952c98ec5eb90bd4981b11e9d7d769fb7586c","count":247});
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
