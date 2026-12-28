(function(){
  "use strict";
  var manifest = Object.freeze({"data":"venue-data.ee6bbbd9d4ac8b24.js","sha256":"ee6bbbd9d4ac8b24aeb79ea1b9fddce8306614208c43f955b58d379916dcaacc","count":170});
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
