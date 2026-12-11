(function(){
  "use strict";
  var manifest = Object.freeze({"data":"venue-data.ad52464388d3d4b1.js","sha256":"ad52464388d3d4b101b9559abf714f0ea93441ca4aafe14164ee0191bda23e63","count":170});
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
