(function(){
  "use strict";
  var manifest = Object.freeze({"data":"venue-data.c774f38f37d9095f.js","sha256":"c774f38f37d9095f89b909f85429da6737ff531bbac055759b5a748fb48863cb","count":171});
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
