(function(){
  "use strict";
  var manifest = Object.freeze({"data":"genre-data.68b10b7bf564fff5.js","sha256":"68b10b7bf564fff537594d6e1bea337c2297aebe7fd9d7e960b5838702db8e2b","count":249});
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
