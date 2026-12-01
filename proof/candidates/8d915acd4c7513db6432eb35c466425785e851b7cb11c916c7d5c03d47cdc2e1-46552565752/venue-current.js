(function(){
  "use strict";
  var manifest = Object.freeze({"data":"venue-data.03cad9cfcc059f38.js","sha256":"03cad9cfcc059f380036fae169c3dcbb4d0082e53b08aacc5183c9bcda6482f4","count":175});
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
