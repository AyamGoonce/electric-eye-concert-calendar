(function(){
  "use strict";
  var manifest = Object.freeze({"data":"venue-data.9fada06e3761cccb.js","sha256":"9fada06e3761cccbb5368efd8b09c2ae6829c023f9bf51cd9b386a33f7c2037f","count":171});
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
