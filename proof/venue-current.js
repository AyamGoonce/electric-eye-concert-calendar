(function(){
  "use strict";
  var manifest = Object.freeze({"data":"venue-data.acea4bad8cfb3203.js","sha256":"acea4bad8cfb3203dc2759d16ab08dcc530e6bd57e3004c0943e58e9af6e4e74","count":170});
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
