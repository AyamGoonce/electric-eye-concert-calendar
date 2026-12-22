(function(){
  "use strict";
  var manifest = Object.freeze({"data":"venue-data.863e71b894becaaa.js","sha256":"863e71b894becaaa89eb2b5432c32e41d18777efbf5d282f0ddbd05f393d1b4b","count":166});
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
