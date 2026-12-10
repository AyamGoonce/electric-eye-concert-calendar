(function(){
  "use strict";
  var manifest = Object.freeze({"data":"genre-data.abd47952e8d4b286.js","sha256":"abd47952e8d4b2864eb1e657a166a4fb09275eed56fb143b8004a5719f0390b3","count":247});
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
