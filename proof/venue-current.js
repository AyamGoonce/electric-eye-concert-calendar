(function(){
  "use strict";
  var manifest = Object.freeze({"data":"venue-data.d66a42a0688bbe3d.js","sha256":"d66a42a0688bbe3d5d42cc55d90e321dc6f306fb177ea0aad4de9e66123c52ef","count":177});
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
