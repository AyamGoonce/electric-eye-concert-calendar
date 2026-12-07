(function(){
  "use strict";
  var manifest = Object.freeze({"data":"venue-data.ae42c52c952e5b5e.js","sha256":"ae42c52c952e5b5eba4d27f863be6fc2de494ace995c2f88f0d4562ed9cdfa99","count":173});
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
