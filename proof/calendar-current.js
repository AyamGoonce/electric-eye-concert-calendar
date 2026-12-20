(function(){
  "use strict";
  var manifest = Object.freeze({"data":"calendar-data.4a1e648057d9a541.js","sha256":"4a1e648057d9a5410843c22c4cea4c69618806e9520f9da568d089df0d0e6755","count":2169,"publishedAt":"2026-12-20T19:22:47Z","state":"calendar-state.json","stateSha256":"698558b1e7eed94d775425876fac6a0af17ee9c2a04f509590d2e63fa0352e3a","sourceState":"calendar-source-state.json","sourceStateSha256":"e3efbb5638f1ac6dd6f94c8bfe520177124bca712e2fa450db62c9f2c01d88d1"});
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
