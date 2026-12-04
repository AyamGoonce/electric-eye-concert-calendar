(function(){
  "use strict";
  var manifest = Object.freeze({"data":"venue-data.bec12a880b3bf558.js","sha256":"bec12a880b3bf558cb194243e364f2ae04497d87ac0627e2d40956ee5b0273ff","count":176});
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
