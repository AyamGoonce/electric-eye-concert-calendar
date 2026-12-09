(function(){
  "use strict";
  var manifest = Object.freeze({"data":"genre-data.05f513acc324d91b.js","sha256":"05f513acc324d91bb7e24730df195a42ab7afd1e91808a0ca7fcef8acfb36462","count":247});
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
