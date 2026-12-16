(function(){
  "use strict";
  var manifest = Object.freeze({"data":"venue-data.e1c6c52d631e43f5.js","sha256":"e1c6c52d631e43f5576a850de8ab5135127e0e16b44d5536cc27c360fa6e0e2b","count":171});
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
