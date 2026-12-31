(function(){
  "use strict";
  var manifest = Object.freeze({"data":"venue-data.dc7bedf3f8e15fc6.js","sha256":"dc7bedf3f8e15fc6308d614682acf7c96f214223d09505e19805bac507b7f041","count":173});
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
