(function(){
  "use strict";
  var manifest = Object.freeze({"data":"venue-data.c2ba17084bd180e7.js","sha256":"c2ba17084bd180e726929914fc7d3b900678d6c4a93d482706f67becd91c1c91","count":176});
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
