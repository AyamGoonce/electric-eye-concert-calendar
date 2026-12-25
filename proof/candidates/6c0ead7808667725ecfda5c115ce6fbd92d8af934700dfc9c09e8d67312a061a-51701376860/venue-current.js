(function(){
  "use strict";
  var manifest = Object.freeze({"data":"venue-data.eb992d156938e2d0.js","sha256":"eb992d156938e2d0a2288c66e5e8be5ae5ab390c27867900ee70bd04e491f645","count":170});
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
