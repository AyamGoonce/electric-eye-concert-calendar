(function(){
  "use strict";
  var manifest = Object.freeze({"data":"genre-data.45c3fe3460f6fa3c.js","sha256":"45c3fe3460f6fa3cea49071edae9f44f5f5bcf6ac87f020a7ffc6d21fdeb24c3","count":275});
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
