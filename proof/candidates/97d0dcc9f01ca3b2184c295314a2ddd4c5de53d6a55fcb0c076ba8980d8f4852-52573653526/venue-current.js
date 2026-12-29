(function(){
  "use strict";
  var manifest = Object.freeze({"data":"venue-data.7b49911dbf77e3ab.js","sha256":"7b49911dbf77e3abd1c0f7993a0acdcc5796eeaf06464001ddd44d546c1995c8","count":171});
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
