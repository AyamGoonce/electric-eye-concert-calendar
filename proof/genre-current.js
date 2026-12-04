(function(){
  "use strict";
  var manifest = Object.freeze({"data":"genre-data.5f530a15c759e4b4.js","sha256":"5f530a15c759e4b4a8b28be4fd60ecb3ff999e2f3386a757ce5f197c7db46fcb","count":247});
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
