(function(){
  "use strict";
  var manifest = Object.freeze({"data":"genre-data.634e45cfa0e9215d.js","sha256":"634e45cfa0e9215dec6cc7b087b909bcc8f3ab762ac4bdd4240e2e55a7d99f04","count":247});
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
