(function(){
  "use strict";
  var manifest = Object.freeze({"data":"genre-data.fc914c51a3fbacee.js","sha256":"fc914c51a3fbacee680b411da6e7ad102d7d7815140959775959a5acf9c42d1e","count":274});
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
