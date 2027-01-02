(function(){
  "use strict";
  var manifest = Object.freeze({"data":"genre-data.6fe2da57dc2f82b8.js","sha256":"6fe2da57dc2f82b8558ba8777f4a9b840ca3997daa7ef4eb83ce1b50f1eb8637","count":275});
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
