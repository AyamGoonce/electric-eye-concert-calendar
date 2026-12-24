(function(){
  "use strict";
  var manifest = Object.freeze({"data":"venue-data.92e2fa609ef53eea.js","sha256":"92e2fa609ef53eea1a93d7d1de5fd8bb130f2c496d3d5063e7a60e01828f3164","count":170});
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
