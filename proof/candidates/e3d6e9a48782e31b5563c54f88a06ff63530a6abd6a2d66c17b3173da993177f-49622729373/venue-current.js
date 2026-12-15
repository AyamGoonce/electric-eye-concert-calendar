(function(){
  "use strict";
  var manifest = Object.freeze({"data":"venue-data.81f8c4d24f3ad654.js","sha256":"81f8c4d24f3ad654e4bc54803efed271b5aa31df897f376de8ae0becd3dac8b8","count":168});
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
