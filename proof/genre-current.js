(function(){
  "use strict";
  var manifest = Object.freeze({"data":"genre-data.1bfacfd6fd0da858.js","sha256":"1bfacfd6fd0da858eab0f1640a44cb6df5a46279da3994e888da5276fd9cfb31","count":244});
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
