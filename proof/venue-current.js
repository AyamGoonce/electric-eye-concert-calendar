(function(){
  "use strict";
  var manifest = Object.freeze({"data":"venue-data.7c84e9085b34d90e.js","sha256":"7c84e9085b34d90e46b13b36880e01aff10d3b5b79d61082b6c0b31107cef2f4","count":172});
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
