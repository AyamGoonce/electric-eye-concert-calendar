(function(){
  "use strict";
  var manifest = Object.freeze({"data":"venue-data.b766e1bbb1e33985.js","sha256":"b766e1bbb1e339859bd6003021d4385bb813d6ef15d1f97c195dd137d737d700","count":170});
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
