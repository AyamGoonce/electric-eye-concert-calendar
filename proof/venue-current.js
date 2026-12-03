(function(){
  "use strict";
  var manifest = Object.freeze({"data":"venue-data.e803e73a13e36e1a.js","sha256":"e803e73a13e36e1af43ed01d9e159ccd08bea06caa956bdd4e0852a52ca1f197","count":180});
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
