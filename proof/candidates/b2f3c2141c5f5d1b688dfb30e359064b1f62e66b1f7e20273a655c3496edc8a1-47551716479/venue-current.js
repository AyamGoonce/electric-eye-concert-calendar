(function(){
  "use strict";
  var manifest = Object.freeze({"data":"venue-data.2c10dc3823e66f35.js","sha256":"2c10dc3823e66f351c624749a006a253cddded38b85c9922fcfcbd018f031d66","count":175});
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
