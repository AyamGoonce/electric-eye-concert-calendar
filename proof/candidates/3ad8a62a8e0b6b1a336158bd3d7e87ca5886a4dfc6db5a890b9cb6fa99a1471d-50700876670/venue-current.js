(function(){
  "use strict";
  var manifest = Object.freeze({"data":"venue-data.479202608a0f6f7a.js","sha256":"479202608a0f6f7ac6022a72dd89616a1191d5bcda52fc1b9dabccbdf5e244ae","count":167});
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
