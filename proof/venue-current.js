(function(){
  "use strict";
  var manifest = Object.freeze({"data":"venue-data.1195f47d30625296.js","sha256":"1195f47d30625296429e3688d0500e448ef2f24d9fdb4a51cb9daa9a03dae19d","count":172});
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
