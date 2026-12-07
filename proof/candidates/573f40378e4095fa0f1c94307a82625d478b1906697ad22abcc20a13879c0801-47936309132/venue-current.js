(function(){
  "use strict";
  var manifest = Object.freeze({"data":"venue-data.bfe0d57af674466e.js","sha256":"bfe0d57af674466e7c59f0a9e10b766b97d139e2e01fe393277a9ca58257c53e","count":174});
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
