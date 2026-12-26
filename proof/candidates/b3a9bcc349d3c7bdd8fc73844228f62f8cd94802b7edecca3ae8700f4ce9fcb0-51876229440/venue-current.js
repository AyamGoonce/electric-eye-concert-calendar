(function(){
  "use strict";
  var manifest = Object.freeze({"data":"venue-data.f5574a80ac2fbaff.js","sha256":"f5574a80ac2fbaff051ee7b517205fd9255eed249219eaf51a41c6789a2212bb","count":169});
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
