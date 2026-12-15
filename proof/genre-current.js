(function(){
  "use strict";
  var manifest = Object.freeze({"data":"genre-data.ec988ec3efe07845.js","sha256":"ec988ec3efe07845610903c3eedc2f71baaccb20f24b9ba6fd6b7f2e449eed1b","count":249});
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
