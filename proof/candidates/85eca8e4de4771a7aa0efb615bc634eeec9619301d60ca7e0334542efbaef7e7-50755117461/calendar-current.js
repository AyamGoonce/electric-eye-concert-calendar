(function(){
  "use strict";
  var manifest = Object.freeze({"data":"calendar-data.85eca8e4de4771a7.js","sha256":"85eca8e4de4771a7aa0efb615bc634eeec9619301d60ca7e0334542efbaef7e7","count":2163,"publishedAt":"2026-12-21T08:01:42Z","state":"calendar-state.json","stateSha256":"b2d455b890424c3b5400499f22ae85b716e140786c3c3f532dcb593bcbd054ee","sourceState":"calendar-source-state.json","sourceStateSha256":"6d877b6405862bed471c5147cb7f6ded54ae34d26d96e1c8268ec926c5d336f0"});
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
