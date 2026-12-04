(function(){
  "use strict";
  var manifest = Object.freeze({"data":"genre-data.163bc13fd7ac385c.js","sha256":"163bc13fd7ac385c4c6500ae31551b2dd67934d9c3cfca0fe9a55b9aef0b12e8","count":247});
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
