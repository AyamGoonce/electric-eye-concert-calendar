(function(){
  "use strict";
  var manifest = Object.freeze({"data":"venue-data.db73581e6da7ffb2.js","sha256":"db73581e6da7ffb26c220ac48ea1ebd86cdaf928bebc9cd3e68f207eab321535","count":171});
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
