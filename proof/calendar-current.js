(function(){
  "use strict";
  var manifest = Object.freeze({"data":"calendar-data.3bd91d9e2183b4aa.js","sha256":"3bd91d9e2183b4aae1b807a8d94038c55b982c0a85f1c0931ecf6107b3116c0c","count":2163,"publishedAt":"2026-12-31T23:41:06Z","state":"calendar-state.json","stateSha256":"0f3ecf6d280fe80b0827c668f5864f923e7adb9c647a7b73c224c09e5d85bd82","sourceState":"calendar-source-state.json","sourceStateSha256":"44cc260fc8965b42aaa41ba96759ef353ce0c49ec6991bdc190257c610b6b8eb"});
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
