(function(){
  "use strict";
  var manifest = Object.freeze({"data":"calendar-data.1ab775258d306f74.js","sha256":"1ab775258d306f7441b3cf1fda06aa80f590bba15eef3a802aa50846980e9e42","count":2172,"publishedAt":"2026-12-20T12:08:52Z","state":"calendar-state.json","stateSha256":"cc4cac031c492d604164685b3ddf450afc55e0eef4b90a2fefabd90fc23cef7e","sourceState":"calendar-source-state.json","sourceStateSha256":"1f3692f9fcc14c986313b55d70dd378dcb2345c81f9be2092c7fa79f9f757823"});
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
