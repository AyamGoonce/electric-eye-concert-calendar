(function(){
  "use strict";
  var manifest = Object.freeze({"data":"genre-data.f172f8a2ce64409b.js","sha256":"f172f8a2ce64409bb946002b335faf737a00931c7e136ee084f3b5c9cef9d141","count":275});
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
