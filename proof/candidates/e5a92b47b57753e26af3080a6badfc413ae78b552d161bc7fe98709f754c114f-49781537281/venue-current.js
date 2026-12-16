(function(){
  "use strict";
  var manifest = Object.freeze({"data":"venue-data.7183940f19b25612.js","sha256":"7183940f19b2561273b4bcae6b619dbb75d72e8ee18b6c18dfdb98648a2a27b9","count":171});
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
