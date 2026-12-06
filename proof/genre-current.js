(function(){
  "use strict";
  var manifest = Object.freeze({"data":"genre-data.6edfaa26faaa86d0.js","sha256":"6edfaa26faaa86d048f916bf7d85d4fe09bbda4443f2f475ac1cfb73cc965112","count":247});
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
