(function(){
  "use strict";
  var manifest = Object.freeze({"data":"venue-data.f4182fb3a935673e.js","sha256":"f4182fb3a935673eb1784f3b1486627d3d61e312c5166641eaa8a9d2d619c203","count":178});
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
