(function(){
  "use strict";
  var manifest = Object.freeze({"data":"genre-data.f6a01027ca46187c.js","sha256":"f6a01027ca46187c5739e54daafe62cfc6e91b88c874ccc1bca7f9de2a9a9971","count":274});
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
