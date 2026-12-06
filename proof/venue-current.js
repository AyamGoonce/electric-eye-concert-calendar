(function(){
  "use strict";
  var manifest = Object.freeze({"data":"venue-data.fc976fd57b2fdad2.js","sha256":"fc976fd57b2fdad2db2c24a6cf5f5f5b2fff32e76ae29f3abeda2a74d3b57cb6","count":173});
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
