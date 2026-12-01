(function(){
  "use strict";
  var manifest = Object.freeze({"data":"genre-data.a1f8024c2fbcd529.js","sha256":"a1f8024c2fbcd5298018cc38988a671f1197b41d2fdf516d048ae8427d08e20e","count":244});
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
