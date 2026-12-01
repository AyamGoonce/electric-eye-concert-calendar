(function(){
  "use strict";
  var manifest = Object.freeze({"data":"venue-data.69eee07240e8c1aa.js","sha256":"69eee07240e8c1aa64f3daece5116984d72ce38ba1d51404fc1751b6c374e293","count":177});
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
