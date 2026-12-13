(function(){
  "use strict";
  var manifest = Object.freeze({"data":"venue-data.e0a049a130a6ddaa.js","sha256":"e0a049a130a6ddaae3c30b47a7df53d13d30d8da698e0084f1ec53650d98794b","count":166});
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
