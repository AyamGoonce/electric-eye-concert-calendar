(function(){
  "use strict";
  var manifest = Object.freeze({"data":"venue-data.0a6ac492312ad6b2.js","sha256":"0a6ac492312ad6b28d4620af07bfe7bcbd3280458bbea73766d90b70b8cd2224","count":171});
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
