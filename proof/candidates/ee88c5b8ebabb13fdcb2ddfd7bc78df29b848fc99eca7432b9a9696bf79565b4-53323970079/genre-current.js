(function(){
  "use strict";
  var manifest = Object.freeze({"data":"genre-data.68bb4d8cb5e838bd.js","sha256":"68bb4d8cb5e838bdd7caba86d2692ee4c59a4c33c5227e37d55ee2abfa84c507","count":280});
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
