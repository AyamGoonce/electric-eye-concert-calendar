(function(){
  "use strict";
  var manifest = Object.freeze({"data":"venue-data.bea41db2fd5044f8.js","sha256":"bea41db2fd5044f8f36795054200578ce309b6eb67f9c6447b802c0752e30d1b","count":170});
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
