(function(){
  "use strict";
  var manifest = Object.freeze({"data":"genre-data.302671f1996e8442.js","sha256":"302671f1996e844298e54405a7c82693d9d9ebe9fc6d3d9303e18dddee5b122f","count":273});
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
