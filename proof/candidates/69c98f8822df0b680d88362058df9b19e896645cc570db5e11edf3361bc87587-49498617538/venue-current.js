(function(){
  "use strict";
  var manifest = Object.freeze({"data":"venue-data.657ff2e45ea108fb.js","sha256":"657ff2e45ea108fbf0d5c7f6b2f4384d4ce9b1e4aef4ce73dc5cf5bd41f4858b","count":168});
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
