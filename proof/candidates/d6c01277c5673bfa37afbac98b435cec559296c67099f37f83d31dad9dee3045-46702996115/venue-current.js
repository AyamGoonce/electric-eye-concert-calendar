(function(){
  "use strict";
  var manifest = Object.freeze({"data":"venue-data.0baa59a1e43fc261.js","sha256":"0baa59a1e43fc261c584b465938a498e583b862339a906274a77e96ee83654fb","count":178});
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
