(function(){
  "use strict";
  var manifest = Object.freeze({"data":"calendar-data.1bcade09ecebacbf.js","sha256":"1bcade09ecebacbfb4a62805ebbaea23c6726a6d531b8ae4574a5d90f389c848","count":2165,"publishedAt":"2026-12-31T15:26:58Z","state":"calendar-state.json","stateSha256":"3d571728211a655a558032e9221c7b91e9a7dcb3f2167f2c58b8f71a61c0e2b4","sourceState":"calendar-source-state.json","sourceStateSha256":"87c7e742605e76589a7d13ce58af9112809fc013bc813cf614c3fae384b2954c"});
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
