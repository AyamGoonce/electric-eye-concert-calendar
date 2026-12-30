(function(){
  "use strict";
  var manifest = Object.freeze({"data":"venue-data.7c01805d2e977f9e.js","sha256":"7c01805d2e977f9e7715ad14097a8ffc58323c02b6ca29dc53292dad9970e9c3","count":171});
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
