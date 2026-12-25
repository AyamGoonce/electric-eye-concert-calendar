(function(){
  "use strict";
  var manifest = Object.freeze({"data":"venue-data.952708e177fafc51.js","sha256":"952708e177fafc514eee7ab139aa650a8c8d3686fcc1abb5aee46033cb093d2c","count":170});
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
