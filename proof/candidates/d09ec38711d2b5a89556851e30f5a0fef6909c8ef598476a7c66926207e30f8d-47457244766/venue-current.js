(function(){
  "use strict";
  var manifest = Object.freeze({"data":"venue-data.5a2c9e4ae5fceb30.js","sha256":"5a2c9e4ae5fceb3069636e1d8dd4b72200d0df2979bd8b06cfb42cd95a4cdcb2","count":175});
  var currentSource = document.currentScript && document.currentScript.src;
  window.ElectricEyeVenueManifest = manifest;
  document.dispatchEvent(new CustomEvent("ee:venue-manifest-ready", {detail:manifest}));
  var script = document.createElement("script");
  script.src = new URL(manifest.data, currentSource || window.location.href).href;
  script.onerror = function(){
    document.dispatchEvent(new CustomEvent("ee:venue-data-error", {detail:{reason:"venue data unavailable"}}));
  };
  document.head.appendChild(script);
}());
