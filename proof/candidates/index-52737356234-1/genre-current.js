(function(){
  "use strict";
  var manifest = Object.freeze({"data":"genre-data.2f6ec1933e6e9527.js","sha256":"2f6ec1933e6e9527262662a4911f25b1eea77934e993a963d4111ab2f42a8741","count":275});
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
