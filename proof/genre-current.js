(function(){
  "use strict";
  var manifest = Object.freeze({"data":"genre-data.1d812ed745e1901a.js","sha256":"1d812ed745e1901af799ff52954cf61d7bf3555dc9059a0a8339fb5f0ab6b559","count":247});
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
