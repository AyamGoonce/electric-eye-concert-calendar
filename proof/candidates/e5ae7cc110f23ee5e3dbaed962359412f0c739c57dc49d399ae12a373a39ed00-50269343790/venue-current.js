(function(){
  "use strict";
  var manifest = Object.freeze({"data":"venue-data.8f28f78991a36f51.js","sha256":"8f28f78991a36f518cdb4c415190c065fa254b02dcde1ad96038c3b13e441551","count":171});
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
