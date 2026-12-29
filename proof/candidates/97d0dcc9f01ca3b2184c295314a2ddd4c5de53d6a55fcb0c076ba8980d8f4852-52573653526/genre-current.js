(function(){
  "use strict";
  var manifest = Object.freeze({"data":"genre-data.6aa4c3f735cbfee8.js","sha256":"6aa4c3f735cbfee8a935a1d4ad89a2a55df63976ffe6c044dcab81110ae2412a","count":275});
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
