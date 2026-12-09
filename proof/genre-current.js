(function(){
  "use strict";
  var manifest = Object.freeze({"data":"genre-data.a44350174090931f.js","sha256":"a44350174090931f7ffbb2f0eb55a942a196f1b5061a7a33b7ad7b5eb1898229","count":247});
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
