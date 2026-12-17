(function(){
  "use strict";
  var manifest = Object.freeze({"data":"venue-data.88b382e65fd0f5d5.js","sha256":"88b382e65fd0f5d5e19662222ed26095dd1d43ca103d9b9c950c46ced48d4a58","count":172});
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
