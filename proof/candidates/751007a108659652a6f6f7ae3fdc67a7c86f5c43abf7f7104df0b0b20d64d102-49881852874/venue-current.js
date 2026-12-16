(function(){
  "use strict";
  var manifest = Object.freeze({"data":"venue-data.6abb58bb73adc305.js","sha256":"6abb58bb73adc305d2836c2b91e181a7ef5f717e6ce2c99b98eb142770acbc57","count":172});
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
