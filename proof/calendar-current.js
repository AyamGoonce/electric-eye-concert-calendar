(function(){
  "use strict";
  var manifest = Object.freeze({"data":"calendar-data.e5ae7cc110f23ee5.js","sha256":"e5ae7cc110f23ee5e3dbaed962359412f0c739c57dc49d399ae12a373a39ed00","count":2194,"publishedAt":"2026-12-18T09:53:39Z","state":"calendar-state.json","stateSha256":"923e3e0959eb3de0d6eb8b7c004c751629bb208c0ce6ff793c45844136aae660","sourceState":"calendar-source-state.json","sourceStateSha256":"dc7b89938aef1e60cce6993fa49b2f415e6f37351e56e3379e4d9fbf6f1ef088"});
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
