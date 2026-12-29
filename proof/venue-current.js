(function(){
  "use strict";
  var manifest = Object.freeze({"data":"venue-data.40a75b3cb6ab3975.js","sha256":"40a75b3cb6ab3975de53bd69f883ba5c65e4fe380df74c71a70d78cb51b505ee","count":170});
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
