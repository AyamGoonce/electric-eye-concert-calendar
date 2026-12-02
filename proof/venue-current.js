(function(){
  "use strict";
  var manifest = Object.freeze({"data":"venue-data.3dddfd13bbbb21fb.js","sha256":"3dddfd13bbbb21fb011f32e15ec3e4171d9b42103acab550230f4580d2b5f179","count":178});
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
