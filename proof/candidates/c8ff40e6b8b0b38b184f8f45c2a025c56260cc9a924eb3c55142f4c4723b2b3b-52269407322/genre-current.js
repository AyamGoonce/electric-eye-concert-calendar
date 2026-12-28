(function(){
  "use strict";
  var manifest = Object.freeze({"data":"genre-data.5b3f9613bc1b9b08.js","sha256":"5b3f9613bc1b9b081343f94dfcad99998b08f26ccfa3c59117b18c92b76177aa","count":275});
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
