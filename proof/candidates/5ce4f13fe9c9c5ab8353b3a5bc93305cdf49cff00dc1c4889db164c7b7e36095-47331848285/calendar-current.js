(function(){
  "use strict";
  var manifest = Object.freeze({"data":"calendar-data.5ce4f13fe9c9c5ab.js","sha256":"5ce4f13fe9c9c5ab8353b3a5bc93305cdf49cff00dc1c4889db164c7b7e36095","count":2114,"publishedAt":"2026-12-04T12:11:19Z","state":"calendar-state.json","stateSha256":"1038507b9ecac032245eabd669c88b519532086803fb3dd6ec88586e84715dde","sourceState":"calendar-source-state.json","sourceStateSha256":"b6f955a8040da92f38d8f3929619a07203aef6d3cb77e7f84c6ec694109fed91"});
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
