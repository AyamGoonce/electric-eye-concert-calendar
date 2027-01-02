(function(){
  "use strict";
  var manifest = Object.freeze({"data":"genre-data.18bcd5f1454d4481.js","sha256":"18bcd5f1454d448194016ee97f199784222cda8f91f8c2f1be47c59373eee71c","count":274});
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
