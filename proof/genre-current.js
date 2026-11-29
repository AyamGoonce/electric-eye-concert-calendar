(function(){
  "use strict";
  var manifest = Object.freeze({"data":"genre-data.d5b7cac05cfa7f2f.js","sha256":"d5b7cac05cfa7f2fcb0bf4621a6db156fd7cb0c7001d927f0b00726193eea6dd","count":244});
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
