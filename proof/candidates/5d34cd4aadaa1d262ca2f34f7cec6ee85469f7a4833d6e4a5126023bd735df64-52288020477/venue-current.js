(function(){
  "use strict";
  var manifest = Object.freeze({"data":"venue-data.19fdcafdf3c6a485.js","sha256":"19fdcafdf3c6a4851eed2a1a9ac8d154530872d535fd44b1eea8c01ce51180f8","count":170});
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
