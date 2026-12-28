(function(){
  "use strict";
  var manifest = Object.freeze({"data":"calendar-data.bee283057e8492ce.js","sha256":"bee283057e8492cec7b2b4900ca660769fcdd1d9566268dfcc9b7af0438504c5","count":2167,"publishedAt":"2026-12-28T22:39:36Z","state":"calendar-state.json","stateSha256":"8b8488ce4f55316203d20a0827489802c217683782073a028c7e18c0761f6446","sourceState":"calendar-source-state.json","sourceStateSha256":"2ad02b0bfa0c6a5d97fc0ed09d9c2f64178677610ae0b604beba5f79676d1a42"});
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
