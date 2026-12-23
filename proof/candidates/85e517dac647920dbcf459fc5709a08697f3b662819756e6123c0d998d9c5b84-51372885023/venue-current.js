(function(){
  "use strict";
  var manifest = Object.freeze({"data":"venue-data.6c5fb0fd1c6339f1.js","sha256":"6c5fb0fd1c6339f109e3ac441032bd5fd43add9eb5461a23def4a5940b103431","count":167});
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
