(function(){
  "use strict";
  var manifest = Object.freeze({"data":"venue-data.a1e261850db0c701.js","sha256":"a1e261850db0c701706939378d083b05ca0bacd876cfd6ef4b5039a26e277436","count":174});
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
