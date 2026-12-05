(function(){
  "use strict";
  var manifest = Object.freeze({"data":"venue-data.ceb0665c82bb7c16.js","sha256":"ceb0665c82bb7c16622abb731217cc365e98d14b8b2148e5ae1f34b8415c3bc5","count":175});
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
