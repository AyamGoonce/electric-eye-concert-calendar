(function(){
  "use strict";
  var manifest = Object.freeze({"data":"genre-data.1f04db2e2db6961a.js","sha256":"1f04db2e2db6961a99fc4e495b23770be8b973632cfda2dee6ee057b81a27fb2","count":275});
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
