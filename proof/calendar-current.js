(function(){
  "use strict";
  var manifest = Object.freeze({"data":"calendar-data.fa30266b39e19412.js","sha256":"fa30266b39e19412af5ea87b1caa36ac7d4e79405fae7ff8e7bcda28230feca0","count":2165,"publishedAt":"2026-12-31T10:22:34Z","state":"calendar-state.json","stateSha256":"17f8a6e058d214a4bb7096ea2225e1befdd0b87ae83e24bf1b1c1290b84100e0","sourceState":"calendar-source-state.json","sourceStateSha256":"c639928f45c2ecad1e9cc7ce919e2d321879feec6c3a99f67764184999d6b477"});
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
