(function(){
  "use strict";
  var manifest = Object.freeze({"data":"venue-data.f7985eb42fce9d0b.js","sha256":"f7985eb42fce9d0b37008c3a4981d5159f360eba7a9d30f720b534c9dafd4171","count":167});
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
