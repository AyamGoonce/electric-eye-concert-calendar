(function(){
  "use strict";
  var manifest = Object.freeze({"data":"venue-data.d99d6a24febae17d.js","sha256":"d99d6a24febae17d9bed57dee6166ddd4c66a70e0a66b692b5fa46de73253eb3","count":179});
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
