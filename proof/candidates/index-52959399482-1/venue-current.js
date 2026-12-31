(function(){
  "use strict";
  var manifest = Object.freeze({"data":"venue-data.7a28463c11f760b1.js","sha256":"7a28463c11f760b1ae4a2245d2b08d60ea3831e90b7d6d41d3822b21d975cb15","count":175});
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
