(function(){
  "use strict";
  var manifest = Object.freeze({"data":"genre-data.50e742d0b78ad9f2.js","sha256":"50e742d0b78ad9f25426a5f7809d084247f85e954a1e21267517e7cb9c7fec5e","count":275});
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
