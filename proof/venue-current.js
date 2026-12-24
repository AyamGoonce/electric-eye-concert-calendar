(function(){
  "use strict";
  var manifest = Object.freeze({"data":"venue-data.0d03b17a79bcadd2.js","sha256":"0d03b17a79bcadd22d53b1a7782b3b425212df5daf00cfb262c94c00077cd78a","count":170});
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
