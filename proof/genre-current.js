(function(){
  "use strict";
  var manifest = Object.freeze({"data":"genre-data.7c5a99f68d3a23d6.js","sha256":"7c5a99f68d3a23d632c60e4be7f586af81a58b059ed2d236456a5872a95ad732","count":275});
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
