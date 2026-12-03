(function(){
  "use strict";
  var manifest = Object.freeze({"data":"genre-data.15dfa01e7de22bfb.js","sha256":"15dfa01e7de22bfb7cc2a21e36ce860e0f684f9b123e372568a6b2f3155004bd","count":249});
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
