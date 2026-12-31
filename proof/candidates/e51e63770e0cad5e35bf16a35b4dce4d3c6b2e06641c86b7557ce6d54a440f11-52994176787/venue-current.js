(function(){
  "use strict";
  var manifest = Object.freeze({"data":"venue-data.e55b84d824b9de8b.js","sha256":"e55b84d824b9de8b5222fe7dffedc952334d1ae34fb1a00ca22e9196e23617fd","count":175});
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
