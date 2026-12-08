(function(){
  "use strict";
  var manifest = Object.freeze({"data":"venue-data.36b5d6c609ca42df.js","sha256":"36b5d6c609ca42df72572bb5c559248c00d0c319601f08d1f461dbead2ac0e4c","count":172});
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
