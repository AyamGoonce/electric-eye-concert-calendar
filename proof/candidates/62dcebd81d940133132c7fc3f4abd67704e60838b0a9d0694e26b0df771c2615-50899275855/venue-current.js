(function(){
  "use strict";
  var manifest = Object.freeze({"data":"venue-data.7d0f7fa80fca518e.js","sha256":"7d0f7fa80fca518e9c285a278d731b028c971f7ba52b6374ed3f5a97523c67c8","count":166});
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
