(function(){
  "use strict";
  var manifest = Object.freeze({"data":"venue-data.5c947610ed780ed2.js","sha256":"5c947610ed780ed2f0d03a3ba669be77168149df7c0d021f4fc132ed2b17c0b6","count":171});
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
