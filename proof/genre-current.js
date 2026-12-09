(function(){
  "use strict";
  var manifest = Object.freeze({"data":"genre-data.e29a229313773bc6.js","sha256":"e29a229313773bc600e58cefb7afc4a8b9d2ee5f0f6902fd96e8d18ebeefeb4d","count":247});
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
