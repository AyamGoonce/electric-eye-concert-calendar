(function(){
  "use strict";
  var manifest = Object.freeze({"data":"genre-data.34f80feb5aecfa2e.js","sha256":"34f80feb5aecfa2e9b90dad0462e650ec6825d973726c87ff4744d5bcfd24f9a","count":275});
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
