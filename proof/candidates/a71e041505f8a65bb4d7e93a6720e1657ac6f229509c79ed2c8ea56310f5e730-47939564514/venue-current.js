(function(){
  "use strict";
  var manifest = Object.freeze({"data":"venue-data.5ee06b8e4d7e43cf.js","sha256":"5ee06b8e4d7e43cf62458434a2776a066a97a3eebd06d1dbf76dcb122e0b4f5b","count":173});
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
