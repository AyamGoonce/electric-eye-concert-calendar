(function(){
  "use strict";
  var manifest = Object.freeze({"data":"genre-data.30abd7e185f80b20.js","sha256":"30abd7e185f80b20f13132247aa7f10320fefffa39323fb9945c93e0c6e9cbb5","count":247});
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
