(function(){
  "use strict";
  var manifest = Object.freeze({"data":"genre-data.377c7aff8b58189f.js","sha256":"377c7aff8b58189f0141e59229093db85dd4f6f1e5679781b4ebc24c77f70bb4","count":247});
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
