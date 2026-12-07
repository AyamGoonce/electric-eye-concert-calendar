(function(){
  "use strict";
  var manifest = Object.freeze({"data":"genre-data.8ab2ec7bfcb47ec4.js","sha256":"8ab2ec7bfcb47ec442ecb45269062a0e4df327a8f410088b3be8c05873ec483c","count":247});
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
