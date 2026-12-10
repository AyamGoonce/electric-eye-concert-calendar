(function(){
  "use strict";
  var manifest = Object.freeze({"data":"venue-data.58467177e3aaf895.js","sha256":"58467177e3aaf8951a6c54ee37a9012cd0c9070d6d3a6ff3221d83cea6ec6d8f","count":172});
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
