(function(){
  "use strict";
  var manifest = Object.freeze({"data":"genre-data.6adfe1304f39f4f0.js","sha256":"6adfe1304f39f4f00a3fad7c4cad13148639191e7866b8773530042a904b0a5f","count":244});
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
