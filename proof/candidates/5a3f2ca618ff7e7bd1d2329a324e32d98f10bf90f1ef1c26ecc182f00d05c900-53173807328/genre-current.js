(function(){
  "use strict";
  var manifest = Object.freeze({"data":"genre-data.7085b3b3e330c4c2.js","sha256":"7085b3b3e330c4c26c5e0f0f94e2a424cabb3043935dc356f32674e53303cd0e","count":275});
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
