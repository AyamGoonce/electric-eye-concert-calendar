(function(){
  "use strict";
  var manifest = Object.freeze({"data":"venue-data.fb7abf2c2888abb7.js","sha256":"fb7abf2c2888abb71f0b6423a30c553e9bb1cd6a46abc7360ac728c50e0132d6","count":179});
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
