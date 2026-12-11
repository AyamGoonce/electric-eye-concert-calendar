(function(){
  "use strict";
  var manifest = Object.freeze({"data":"venue-data.9c3bfe7eff88c49f.js","sha256":"9c3bfe7eff88c49f10cff70710880e57c1f99099f76f6bfea72d6b3fa5197c55","count":170});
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
