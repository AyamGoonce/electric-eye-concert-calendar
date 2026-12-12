(function(){
  "use strict";
  var manifest = Object.freeze({"data":"genre-data.0a6d0d63b69d08f7.js","sha256":"0a6d0d63b69d08f778ffbfa0d5f94282e82e5da4b30c0cfff8e54e2a505d1985","count":247});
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
