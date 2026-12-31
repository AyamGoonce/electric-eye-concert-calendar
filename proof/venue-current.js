(function(){
  "use strict";
  var manifest = Object.freeze({"data":"venue-data.6c20f1fc4421bf48.js","sha256":"6c20f1fc4421bf48e48f134314c4e8455ef3a56b8ccd628a4b827b08d745f753","count":173});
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
