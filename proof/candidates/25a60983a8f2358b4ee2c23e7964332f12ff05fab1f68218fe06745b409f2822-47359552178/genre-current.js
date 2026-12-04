(function(){
  "use strict";
  var manifest = Object.freeze({"data":"genre-data.ee2fb790840b56d2.js","sha256":"ee2fb790840b56d21d84db2f2f8f17fd6aed472d775ee526be6a0a4ece1af952","count":247});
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
