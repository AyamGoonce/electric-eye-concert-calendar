(function(){
  "use strict";
  var manifest = Object.freeze({"data":"venue-data.8c8a70f95f559aa1.js","sha256":"8c8a70f95f559aa1b868513650232cdb22777f192902ebc5e35124806ec8f2ec","count":170});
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
