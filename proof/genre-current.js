(function(){
  "use strict";
  var manifest = Object.freeze({"data":"genre-data.ad112f5ad2406cc7.js","sha256":"ad112f5ad2406cc71f7008db5ced56ba2ef12189604d2e0a829040f3d551d931","count":244});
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
