(function(){
  "use strict";
  var manifest = Object.freeze({"data":"venue-data.e1be6490658fadcc.js","sha256":"e1be6490658fadcc1121711838d87bfb36c1db2bf1040fc8d4e55a08973f1768","count":167});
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
