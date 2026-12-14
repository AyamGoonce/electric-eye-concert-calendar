(function(){
  "use strict";
  var manifest = Object.freeze({"data":"venue-data.e99ce1f7a1191ecf.js","sha256":"e99ce1f7a1191ecfba7f96de3c81ed1e70d9b396803bd997fa3fd316b1efc92d","count":166});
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
