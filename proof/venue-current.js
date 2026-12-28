(function(){
  "use strict";
  var manifest = Object.freeze({"data":"venue-data.0edc097559a926ef.js","sha256":"0edc097559a926ef29ac1de58eb469e41b41839fdfd7d2b4c4ee80661faa80ae","count":170});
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
