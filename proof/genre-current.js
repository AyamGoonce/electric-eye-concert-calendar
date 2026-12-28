(function(){
  "use strict";
  var manifest = Object.freeze({"data":"genre-data.391a3414e531400e.js","sha256":"391a3414e531400e2ffac64b7a4aeb3a1466ec6c22e2be22ce6c8ff4fb63a605","count":275});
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
