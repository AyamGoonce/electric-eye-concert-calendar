(function(){
  "use strict";
  var manifest = Object.freeze({"data":"venue-data.bfd5ce8fa210919e.js","sha256":"bfd5ce8fa210919ef398a3e49d02efc74f9a76638d679e25022f1b0f139987c9","count":175});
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
