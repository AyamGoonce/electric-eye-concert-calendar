(function(){
  "use strict";
  var manifest = Object.freeze({"data":"genre-data.4ed90c12f387a3cb.js","sha256":"4ed90c12f387a3cb49d574fc36a47b07680a5dc137590fbff84a8f768778d205","count":247});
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
