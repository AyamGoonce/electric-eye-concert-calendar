(function(){
  "use strict";
  var manifest = Object.freeze({"data":"venue-data.2115f9aab5bf2807.js","sha256":"2115f9aab5bf2807851f7e4bc8b7447be12e0683c053e76412b681525547fadc","count":168});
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
