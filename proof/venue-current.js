(function(){
  "use strict";
  var manifest = Object.freeze({"data":"venue-data.22d9ff9ae500ba3e.js","sha256":"22d9ff9ae500ba3e7571c0785b3cf171195a01c0992c478da7b5db04178180f5","count":165});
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
