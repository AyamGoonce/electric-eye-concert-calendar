(function(){
  "use strict";
  var manifest = Object.freeze({"data":"calendar-data.007cf4d5a996a319.js","sha256":"007cf4d5a996a319a53464bad669c6089ae8a0dcdbb048870e9a4782e504c23c","count":2168,"publishedAt":"2026-12-21T17:51:00Z","state":"calendar-state.json","stateSha256":"799464eb1649c07f3a430957dce3126de54e457aeab4bedfb593126e6c6e78f9","sourceState":"calendar-source-state.json","sourceStateSha256":"5c49b903f574f7cef6c8e69c27c7845ff316e275183cb4b7083e9cd6f7cf8bc0"});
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
