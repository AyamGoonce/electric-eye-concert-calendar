(function(){
  "use strict";
  var manifest = Object.freeze({"data":"genre-data.d10ff416504ed7e8.js","sha256":"d10ff416504ed7e81722bee3c6bc44116650f3628c81cbbf634c74dbc9fd9ca9","count":244});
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
