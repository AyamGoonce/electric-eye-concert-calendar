(function(){
  "use strict";
  var manifest = Object.freeze({"data":"venue-data.eb48c2f0632276b7.js","sha256":"eb48c2f0632276b72ea1dccaa8cb1b6f1e9e19ba26bc83aac8a889c6d31517a2","count":175});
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
