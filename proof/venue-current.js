(function(){
  "use strict";
  var manifest = Object.freeze({"data":"venue-data.9f38fb576e3aede2.js","sha256":"9f38fb576e3aede2abfae85f8319f4178701bb0c5389b2a06abf399a0a37522a","count":166});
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
