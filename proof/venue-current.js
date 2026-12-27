(function(){
  "use strict";
  var manifest = Object.freeze({"data":"venue-data.ee00168c14644f70.js","sha256":"ee00168c14644f7062f580f44b7033a58d8befd75fb56d356fe25fe908711669","count":170});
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
