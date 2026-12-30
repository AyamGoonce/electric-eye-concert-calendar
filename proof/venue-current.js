(function(){
  "use strict";
  var manifest = Object.freeze({"data":"venue-data.8743af9babb5cfa2.js","sha256":"8743af9babb5cfa2cbb178cdd7c65a335449b85ad9731068db03c00a52ff35c5","count":172});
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
