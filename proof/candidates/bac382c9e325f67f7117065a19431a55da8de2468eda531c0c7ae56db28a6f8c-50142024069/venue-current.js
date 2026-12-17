(function(){
  "use strict";
  var manifest = Object.freeze({"data":"venue-data.ba4375364cd659ea.js","sha256":"ba4375364cd659ea410acad662864cf080785a1e3894a2f62ef5dace6e51dfcd","count":172});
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
