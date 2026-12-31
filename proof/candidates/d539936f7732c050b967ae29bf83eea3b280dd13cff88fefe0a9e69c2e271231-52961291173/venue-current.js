(function(){
  "use strict";
  var manifest = Object.freeze({"data":"venue-data.4195fb7c9bcd80af.js","sha256":"4195fb7c9bcd80af4dac30b192742d72c9ef801e59b9fbc037442411016c1646","count":174});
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
