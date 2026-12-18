(function(){
  "use strict";
  var manifest = Object.freeze({"data":"venue-data.b5bdb5d01b8f4039.js","sha256":"b5bdb5d01b8f4039efcb479b03b94417cbdaf25b021399eca4621aa0c2f5405e","count":171});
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
