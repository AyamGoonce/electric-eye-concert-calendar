(function(){
  "use strict";
  var manifest = Object.freeze({"data":"genre-data.0569398882ff49f7.js","sha256":"0569398882ff49f74b00dd3fc789cca120e04b8596c1b1ada08c9a8b4b540490","count":249});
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
