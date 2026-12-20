(function(){
  "use strict";
  var manifest = Object.freeze({"data":"venue-data.8b4453fa8f7ca878.js","sha256":"8b4453fa8f7ca8783ee34fef066f65d16ccb597044fbf4c42f673b23e897b6c3","count":168});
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
