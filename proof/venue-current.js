(function(){
  "use strict";
  var manifest = Object.freeze({"data":"venue-data.7264f258b13f7097.js","sha256":"7264f258b13f70975ed2c44a629f283bb3b3a4802ef7d15deb08c7a885465ebf","count":171});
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
