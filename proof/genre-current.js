(function(){
  "use strict";
  var manifest = Object.freeze({"data":"genre-data.afa7a04d10be6d84.js","sha256":"afa7a04d10be6d84bf633dcbe9e348cdbe195d4b2ae573b662784ad50d6701a1","count":244});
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
