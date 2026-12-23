(function(){
  "use strict";
  var manifest = Object.freeze({"data":"venue-data.512a48a69db4a925.js","sha256":"512a48a69db4a925ccc50a31e2b88afd3271f2ad1040dd18221cf2644d84363d","count":166});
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
