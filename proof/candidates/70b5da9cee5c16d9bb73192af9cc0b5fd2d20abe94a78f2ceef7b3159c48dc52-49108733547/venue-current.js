(function(){
  "use strict";
  var manifest = Object.freeze({"data":"venue-data.88b462ff908cd08b.js","sha256":"88b462ff908cd08b4cb1680baddab74bc8d1bb0665b3a7507ee884fc0151c134","count":166});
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
