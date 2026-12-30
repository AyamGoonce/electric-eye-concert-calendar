(function(){
  "use strict";
  var manifest = Object.freeze({"data":"venue-data.2b09b81c06b8c59c.js","sha256":"2b09b81c06b8c59cded16ad5e7e574e3cd800146d801b6881a92219bb7d57a65","count":171});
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
