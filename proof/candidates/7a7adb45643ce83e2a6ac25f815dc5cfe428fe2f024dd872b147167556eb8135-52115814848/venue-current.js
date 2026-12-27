(function(){
  "use strict";
  var manifest = Object.freeze({"data":"venue-data.e60a66c60b71bf43.js","sha256":"e60a66c60b71bf43b2e76aadb05f56f08615aeba20e50e072c92d95bd2e94734","count":170});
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
