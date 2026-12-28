(function(){
  "use strict";
  var manifest = Object.freeze({"data":"venue-data.f013051c529fd4cf.js","sha256":"f013051c529fd4cf6c9d91c1d20a06511f7067ad5e7053502734210ccfb93cdb","count":170});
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
