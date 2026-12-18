(function(){
  "use strict";
  var manifest = Object.freeze({"data":"genre-data.4a38423047d96b42.js","sha256":"4a38423047d96b42dfcf54911767f9d4dce11403065bc67c42c5eaef2297cef3","count":273});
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
