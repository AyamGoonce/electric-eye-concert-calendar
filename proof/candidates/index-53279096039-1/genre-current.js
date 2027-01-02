(function(){
  "use strict";
  var manifest = Object.freeze({"data":"genre-data.ab664e182fd686e1.js","sha256":"ab664e182fd686e101bccb572fe5342af6bcd0b2d8c7fa8ea5f2a18caceeae9a","count":275});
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
