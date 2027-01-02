(function(){
  "use strict";
  var manifest = Object.freeze({"data":"genre-data.7c4b8ddfd3c2f733.js","sha256":"7c4b8ddfd3c2f7332183b9ac6fcec221d85a9d1646f0f1de8197fec814d1fbe2","count":274});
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
