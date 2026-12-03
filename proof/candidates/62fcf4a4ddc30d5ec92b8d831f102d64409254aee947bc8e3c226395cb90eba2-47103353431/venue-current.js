(function(){
  "use strict";
  var manifest = Object.freeze({"data":"venue-data.b3048c37dcc20fce.js","sha256":"b3048c37dcc20fcec95d3de9026756cd6c39d07544ca452be12be9b169d70a18","count":178});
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
