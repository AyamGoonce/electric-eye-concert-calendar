(function(){
  "use strict";
  var manifest = Object.freeze({"data":"calendar-data.54d9e6bf75a46435.js","sha256":"54d9e6bf75a46435687a15d19e1c80743aeb768c0b4520d264320ded57e2a403","count":2174,"publishedAt":"2026-12-24T08:48:52Z","state":"calendar-state.json","stateSha256":"b901dcb53a85962fef6fc0cc21f227687c621cca0504c63d78cff20f3ed27603","sourceState":"calendar-source-state.json","sourceStateSha256":"70e3a75e9d603c636adccd3f8fcc3a3fbba07915f97ec7dbc4f70f6a0c765980"});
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
