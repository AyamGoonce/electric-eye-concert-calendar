(function(){
  "use strict";
  var manifest = Object.freeze({"data":"genre-data.02e7b8a3d4066c06.js","sha256":"02e7b8a3d4066c068cb183c0e7d09ba95422a05715720b731326727ccbeaa662","count":244});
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
