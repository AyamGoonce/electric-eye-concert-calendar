(function(){
  "use strict";
  var manifest = Object.freeze({"data":"venue-data.5c41eb7bd394e651.js","sha256":"5c41eb7bd394e651854b21a2e45b5aef037d0fe1332818a48ded391dbdf60efb","count":171});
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
