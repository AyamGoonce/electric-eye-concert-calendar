(function(){
  "use strict";
  var manifest = Object.freeze({"data":"genre-data.f9fce238fd1da33e.js","sha256":"f9fce238fd1da33eedf530e1f6f3415852a06c5b4b4b27f5c1d0cdce1af96267","count":247});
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
