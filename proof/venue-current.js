(function(){
  "use strict";
  var manifest = Object.freeze({"data":"venue-data.54e7b964c4076a4b.js","sha256":"54e7b964c4076a4b20c593704d72bad7c5eb5e7d54fa0ad843eb1a6361eccb52","count":179});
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
