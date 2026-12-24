(function(){
  "use strict";
  var manifest = Object.freeze({"data":"venue-data.2fad8856b64ccdca.js","sha256":"2fad8856b64ccdcaf5a61729a08cdbe35fc2dad3ea15d1db8665a6556ae900ff","count":171});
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
