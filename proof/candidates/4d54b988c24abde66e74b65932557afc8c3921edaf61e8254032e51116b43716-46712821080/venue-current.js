(function(){
  "use strict";
  var manifest = Object.freeze({"data":"venue-data.52b5d210f6fbc4bd.js","sha256":"52b5d210f6fbc4bdab27f6498cc0e9253ab694a02f81dcf857a5daed2f8ca367","count":178});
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
