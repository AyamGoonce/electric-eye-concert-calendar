(function(){
  "use strict";
  var manifest = Object.freeze({"data":"calendar-data.0fe71d0d36109490.js","sha256":"0fe71d0d36109490ef7664708899fa5a07d017583f2c238a9561e7b855eac406","count":2147,"publishedAt":"2026-12-04T19:55:11Z","state":"calendar-state.json","stateSha256":"f09bd95c864629d1c024051d217a598ba7ad55a2ba502994929f992b230d0148","sourceState":"calendar-source-state.json","sourceStateSha256":"3dfa022977f6524066192349ddfd92357947c1d4285308c899db1fbcb50f84a4"});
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
