(function(){
  "use strict";
  var manifest = Object.freeze({"data":"venue-data.5c7a02801114a91e.js","sha256":"5c7a02801114a91ed0962c18af70e7570713c1f6a4cea0d7f86767e06218347c","count":173});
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
