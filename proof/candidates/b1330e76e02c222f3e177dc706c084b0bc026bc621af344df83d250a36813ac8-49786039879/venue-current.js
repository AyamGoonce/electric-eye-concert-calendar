(function(){
  "use strict";
  var manifest = Object.freeze({"data":"venue-data.83456c12cd50ad5a.js","sha256":"83456c12cd50ad5ad40a0a73f04333b2a1710bea46f955df15012a3e25919d0f","count":172});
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
