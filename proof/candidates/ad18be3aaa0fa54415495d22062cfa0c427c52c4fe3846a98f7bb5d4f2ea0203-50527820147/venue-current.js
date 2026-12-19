(function(){
  "use strict";
  var manifest = Object.freeze({"data":"venue-data.585a631ef901f1e0.js","sha256":"585a631ef901f1e0f0b4efcdfd45c0a9aa6063198b10765b0bcee1fa7dcde1ea","count":171});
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
