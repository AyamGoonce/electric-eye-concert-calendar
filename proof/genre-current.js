(function(){
  "use strict";
  var manifest = Object.freeze({"data":"genre-data.afb5d15c89a54bbe.js","sha256":"afb5d15c89a54bbe45dc6f7b68e4fcb956d69c2579ab26cc5c0ef4362e401194","count":274});
  var currentSource = document.currentScript && document.currentScript.src;
  window.ElectricEyeGenreManifest = manifest;
  document.dispatchEvent(new CustomEvent("ee:genre-manifest-ready", {detail:manifest}));
  var script = document.createElement("script");
  script.src = new URL(manifest.data, currentSource || window.location.href).href;
  script.onerror = function(){
    document.dispatchEvent(new CustomEvent("ee:genre-data-error", {detail:{reason:"genre data unavailable"}}));
  };
  document.head.appendChild(script);
}());
