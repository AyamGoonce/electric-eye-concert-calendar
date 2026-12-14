(function(){
  "use strict";
  var manifest = Object.freeze({"data":"venue-data.9aed840d1c0dba71.js","sha256":"9aed840d1c0dba712c4a448ea96f7cbe9c4fa8b9d20e2e2251ce0ffa2709586c","count":167});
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
