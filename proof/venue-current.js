(function(){
  "use strict";
  var manifest = Object.freeze({"data":"venue-data.20a627a92a0f11fb.js","sha256":"20a627a92a0f11fb8820f36b4aebe311a20effda8ce73387a9f7917abe9b08b4","count":170});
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
