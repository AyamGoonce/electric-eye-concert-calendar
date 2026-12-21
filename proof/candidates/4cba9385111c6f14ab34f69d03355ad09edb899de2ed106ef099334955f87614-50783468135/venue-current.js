(function(){
  "use strict";
  var manifest = Object.freeze({"data":"venue-data.4b9d5924d46d884d.js","sha256":"4b9d5924d46d884d84a02770acc355b8211fdeade0bc2d83483a61173adf3846","count":167});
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
