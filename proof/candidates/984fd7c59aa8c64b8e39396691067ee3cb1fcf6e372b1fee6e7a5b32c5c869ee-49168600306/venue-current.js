(function(){
  "use strict";
  var manifest = Object.freeze({"data":"venue-data.99e09f61c9060d09.js","sha256":"99e09f61c9060d0954226b4f07ef17a325ea2d20f2885bd7de7416b21264b6ed","count":166});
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
