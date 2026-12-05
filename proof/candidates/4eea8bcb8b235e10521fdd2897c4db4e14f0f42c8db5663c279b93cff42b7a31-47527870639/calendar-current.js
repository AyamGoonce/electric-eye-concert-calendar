(function(){
  "use strict";
  var manifest = Object.freeze({"data":"calendar-data.4eea8bcb8b235e10.js","sha256":"4eea8bcb8b235e10521fdd2897c4db4e14f0f42c8db5663c279b93cff42b7a31","count":2124,"publishedAt":"2026-12-05T13:58:45Z","state":"calendar-state.json","stateSha256":"2c373600853e6763acd620489888983b4e05624fe1d54eb73f1b326034d18445","sourceState":"calendar-source-state.json","sourceStateSha256":"077426419c29c74865a00fc510defe5b80acc729cbc56c882175ecb1de7c1976"});
  var currentSource = document.currentScript && document.currentScript.src;
  window.ElectricEyeConcertManifest = manifest;
  document.dispatchEvent(new CustomEvent("ee:concert-manifest-ready", {detail:manifest}));
  var script = document.createElement("script");
  script.src = new URL(manifest.data, currentSource || window.location.href).href;
  script.onerror = function(){
    document.dispatchEvent(new CustomEvent("ee:concert-data-error", {detail:{reason:"data asset unavailable"}}));
  };
  document.head.appendChild(script);
}());
