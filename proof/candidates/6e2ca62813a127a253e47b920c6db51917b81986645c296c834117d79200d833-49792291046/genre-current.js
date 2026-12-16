(function(){
  "use strict";
  var manifest = Object.freeze({"data":"genre-data.7b039e4bfeeb2b03.js","sha256":"7b039e4bfeeb2b03110890df007be68072a9739f899a119fcbd3ca7c86da7d2c","count":249});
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
