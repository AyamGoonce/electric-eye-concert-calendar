(function(){
  "use strict";
  var manifest = Object.freeze({"data":"venue-data.bc9bc6ae51b09a34.js","sha256":"bc9bc6ae51b09a34bcae994714ec57f44e853da493524cc467a48f792748e383","count":172});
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
