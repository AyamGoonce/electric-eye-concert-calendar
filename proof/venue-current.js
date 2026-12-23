(function(){
  "use strict";
  var manifest = Object.freeze({"data":"venue-data.fe130863d22b149c.js","sha256":"fe130863d22b149c1a0082337e70d081ce6de365e50ae46f0cb2d7b8a16e0ba7","count":166});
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
