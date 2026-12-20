(function(){
  "use strict";
  var manifest = Object.freeze({"data":"genre-data.3b985b666b059330.js","sha256":"3b985b666b0593302ce0a2610c302ec0463ea3b74c9350e9f5ec7dd8040a3e5e","count":275});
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
