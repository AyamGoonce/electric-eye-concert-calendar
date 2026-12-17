(function(){
  "use strict";
  var manifest = Object.freeze({"data":"venue-data.8faf8fc99e229078.js","sha256":"8faf8fc99e2290780663716f5c1d5d6dd9677b37829ce19f01c064e6606de759","count":173});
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
