(function(){
  "use strict";
  var manifest = Object.freeze({"data":"venue-data.21a97ba55f86fff9.js","sha256":"21a97ba55f86fff9d928f96248dde28e02d01db37b2bfebf290708f64bf64b15","count":175});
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
