(function(){
  "use strict";
  var manifest = Object.freeze({"data":"venue-data.76cc11627ecdb45d.js","sha256":"76cc11627ecdb45d980654a434dc46345db11bd5ac05ad35c5d1fcfeb11eb2b9","count":171});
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
