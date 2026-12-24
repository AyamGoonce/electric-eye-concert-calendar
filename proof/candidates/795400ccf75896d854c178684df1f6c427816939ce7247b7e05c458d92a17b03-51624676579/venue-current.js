(function(){
  "use strict";
  var manifest = Object.freeze({"data":"venue-data.d025cb61f66544e8.js","sha256":"d025cb61f66544e85c42a0cfca1fa10a5ee2096cb5e6b33c2e4abc93e0c8df86","count":170});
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
