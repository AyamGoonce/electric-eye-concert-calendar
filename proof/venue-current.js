(function(){
  "use strict";
  var manifest = Object.freeze({"data":"venue-data.9857acd71d49e9b0.js","sha256":"9857acd71d49e9b05395c2bc72135b1b9be25e8575d025eabc068decbbd4d23c","count":176});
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
