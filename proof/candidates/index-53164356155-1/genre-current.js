(function(){
  "use strict";
  var manifest = Object.freeze({"data":"genre-data.9e89fecb4ff3efae.js","sha256":"9e89fecb4ff3efaee638c323b7357b3fe30841d3293e2ff86bd35b387c939187","count":275});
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
