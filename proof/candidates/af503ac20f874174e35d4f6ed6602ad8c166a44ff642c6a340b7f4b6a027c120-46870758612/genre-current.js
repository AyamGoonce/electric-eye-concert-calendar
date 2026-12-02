(function(){
  "use strict";
  var manifest = Object.freeze({"data":"genre-data.2c2774d5850f58fd.js","sha256":"2c2774d5850f58fd6ec53c2d2aee9b39ca83b147fc5f8cc79b2a79b8d0beebc4","count":244});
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
