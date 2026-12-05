(function(){
  "use strict";
  var manifest = Object.freeze({"data":"genre-data.922e0a10710ecdfd.js","sha256":"922e0a10710ecdfddcb020b07e1a590ea8e3f7af4cc84c87822ac111ca84a1f7","count":247});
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
