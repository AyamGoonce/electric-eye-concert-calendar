(function(){
  "use strict";
  var manifest = Object.freeze({"data":"genre-data.bd7e153b3d72f945.js","sha256":"bd7e153b3d72f9458904594a520bed96894ebf9d91fef6f2e900bfce069a2fbf","count":247});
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
