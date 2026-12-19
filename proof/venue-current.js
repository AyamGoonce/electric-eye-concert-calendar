(function(){
  "use strict";
  var manifest = Object.freeze({"data":"venue-data.a39619d89e2f1584.js","sha256":"a39619d89e2f15840b8719dcaddddbcb2ceed83c8dddbc621f627e3e8359f7ef","count":170});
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
