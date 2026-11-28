(function(){
  "use strict";
  var manifest = Object.freeze({"data":"venue-data.0f5612f79366e555.js","sha256":"0f5612f79366e5557f9c7c0c3ae8412a0be3d4676744ece894bac4c398524abb","count":177});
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
