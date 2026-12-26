(function(){
  "use strict";
  var manifest = Object.freeze({"data":"venue-data.17cc7faa8f420153.js","sha256":"17cc7faa8f4201534acc48b52d351f83319dbcbc9f89a3438b97f108b6c291ba","count":170});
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
