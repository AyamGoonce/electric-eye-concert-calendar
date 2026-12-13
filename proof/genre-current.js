(function(){
  "use strict";
  var manifest = Object.freeze({"data":"genre-data.ec3ed55e022a4849.js","sha256":"ec3ed55e022a484985d67236b04941fd86c4ddf8a942f6d97f31fd06d7c2dd6e","count":247});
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
