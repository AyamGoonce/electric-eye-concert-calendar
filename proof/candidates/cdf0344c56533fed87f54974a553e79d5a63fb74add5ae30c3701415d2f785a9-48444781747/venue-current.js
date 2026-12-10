(function(){
  "use strict";
  var manifest = Object.freeze({"data":"venue-data.c03ffbbeddf46ea5.js","sha256":"c03ffbbeddf46ea50c6f6d35049b32461288e97f894c804d27988c908c66543a","count":167});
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
