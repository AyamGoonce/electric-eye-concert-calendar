(function(){
  "use strict";
  var manifest = Object.freeze({"data":"genre-data.a7bf7d950a2d87f1.js","sha256":"a7bf7d950a2d87f10c81d0b244511602e0efb73b1b9ff4d571420381c71699e7","count":247});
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
