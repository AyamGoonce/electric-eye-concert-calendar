(function(){
  "use strict";
  var manifest = Object.freeze({"data":"venue-data.7192bcded995ec4d.js","sha256":"7192bcded995ec4dc0672f8ac4389825f7e185d29e5a2a9ed543e1ca85542667","count":175});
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
