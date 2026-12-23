(function(){
  "use strict";
  var manifest = Object.freeze({"data":"venue-data.e9a62870fe67f528.js","sha256":"e9a62870fe67f528f5fdd02aacb5885053f18ce7b5cfcaedd5b22e6ced18d478","count":166});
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
