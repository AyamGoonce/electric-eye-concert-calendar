(function(){
  "use strict";
  var manifest = Object.freeze({"data":"venue-data.12c3a07450a5db49.js","sha256":"12c3a07450a5db49dbae67c9d077187c54dde9b88056a7693eaca91001fc2cdf","count":168});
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
