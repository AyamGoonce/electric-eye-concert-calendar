(function(){
  "use strict";
  var manifest = Object.freeze({"data":"venue-data.9dbe6d232eebd4da.js","sha256":"9dbe6d232eebd4da2be517d3eb1f8d1c385384e9d25508bf721b3b743c39575f","count":177});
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
