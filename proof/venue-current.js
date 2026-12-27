(function(){
  "use strict";
  var manifest = Object.freeze({"data":"venue-data.525056ae59a6f575.js","sha256":"525056ae59a6f57502b2ffe021e8786ed07fcbd2f99859c47174d82ef6de8a93","count":170});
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
