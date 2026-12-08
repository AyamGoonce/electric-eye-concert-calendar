(function(){
  "use strict";
  var manifest = Object.freeze({"data":"venue-data.96ca06ba01d72762.js","sha256":"96ca06ba01d7276259e315a6215a0179c91c51835c738e9c0dd25801dc30ecfe","count":172});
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
