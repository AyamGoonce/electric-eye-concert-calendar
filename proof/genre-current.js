(function(){
  "use strict";
  var manifest = Object.freeze({"data":"genre-data.c954295e4052a3e3.js","sha256":"c954295e4052a3e361f4429429df8654fbb45708c222f85bf03faf48933eba58","count":245});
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
