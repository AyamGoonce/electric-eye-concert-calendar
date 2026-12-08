(function(){
  "use strict";
  var manifest = Object.freeze({"data":"venue-data.d39e9ea09497224c.js","sha256":"d39e9ea09497224c5425a62ac2ae4badc30ca15f0d4bd7ae3125158a6b4f6fc1","count":172});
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
