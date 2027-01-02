(function(){
  "use strict";
  var manifest = Object.freeze({"data":"venue-data.70bec77b8913eb2f.js","sha256":"70bec77b8913eb2f24b854f9937a3ca310675e39565ce0971ea566eef3f5e030","count":173});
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
