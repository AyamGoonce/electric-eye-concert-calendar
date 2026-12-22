(function(){
  "use strict";
  var manifest = Object.freeze({"data":"venue-data.71c9ed079193f94d.js","sha256":"71c9ed079193f94d43d4014da2b2fd0c2dee6c6e88b993b6ad9bf087ff46483e","count":166});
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
