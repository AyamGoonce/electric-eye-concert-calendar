(function(){
  "use strict";
  var manifest = Object.freeze({"data":"venue-data.764346fcf33cb92c.js","sha256":"764346fcf33cb92c87e43c2d5fdbaa15c0e22b39735359832d86bb385daed03e","count":178});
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
