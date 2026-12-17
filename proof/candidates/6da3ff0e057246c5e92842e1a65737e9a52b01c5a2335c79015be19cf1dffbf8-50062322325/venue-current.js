(function(){
  "use strict";
  var manifest = Object.freeze({"data":"venue-data.5a0174e09ff9e13b.js","sha256":"5a0174e09ff9e13bf61961fffb733c3ba081cdd177d97968427c961fe1a61cd5","count":172});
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
