(function(){
  "use strict";
  var manifest = Object.freeze({"data":"genre-data.5a863f2a7844c621.js","sha256":"5a863f2a7844c621d869e2c54ebb49ebd51d69ec5b43176dec593e221dbc1f35","count":274});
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
