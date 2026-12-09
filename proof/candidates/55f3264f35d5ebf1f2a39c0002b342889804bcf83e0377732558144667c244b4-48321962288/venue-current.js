(function(){
  "use strict";
  var manifest = Object.freeze({"data":"venue-data.83211e304f398fe7.js","sha256":"83211e304f398fe7e5b8549c0d4ee7448f05d399f7c3d2033ff0f5dc59bac20e","count":173});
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
