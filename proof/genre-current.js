(function(){
  "use strict";
  var manifest = Object.freeze({"data":"genre-data.1cd9c6053c79de64.js","sha256":"1cd9c6053c79de64fc05eddc55d6674b40f5cd381ffbe7a645f282ac8392eafd","count":247});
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
