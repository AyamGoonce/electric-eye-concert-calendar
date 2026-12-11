(function(){
  "use strict";
  var manifest = Object.freeze({"data":"genre-data.f0d6a64b6f6ac020.js","sha256":"f0d6a64b6f6ac020b1b043998595f3c101d1b0edaca856d41e3fb81cd09790b2","count":247});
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
