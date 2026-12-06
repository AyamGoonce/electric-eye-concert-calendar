(function(){
  "use strict";
  var manifest = Object.freeze({"data":"venue-data.7a9f628b3d783108.js","sha256":"7a9f628b3d78310850b207f3c0dae71a003fc78f90021e82c9ecaa0d15cdbd36","count":173});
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
