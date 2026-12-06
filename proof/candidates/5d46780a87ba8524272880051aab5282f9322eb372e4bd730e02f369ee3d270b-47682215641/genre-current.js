(function(){
  "use strict";
  var manifest = Object.freeze({"data":"genre-data.dfbd8bde95139f7d.js","sha256":"dfbd8bde95139f7d2e2438500d30d1ad9ffbc8c7f1751932d7558f7df7ac0ec7","count":247});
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
