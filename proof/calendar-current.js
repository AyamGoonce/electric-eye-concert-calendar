(function(){
  "use strict";
  var manifest = Object.freeze({"data":"calendar-data.c2fcea4ca2742972.js","sha256":"c2fcea4ca274297221d215c0ac0b552ef9908023273fa46c4490748845739876","count":2164,"publishedAt":"2026-12-30T17:21:18Z","state":"calendar-state.json","stateSha256":"e8436ac1a738babf4e77e4735f24edf20cb872d32e174c368bbd4823d5c325eb","sourceState":"calendar-source-state.json","sourceStateSha256":"b14413473669ec126cb529ddfccfd4c0ab9d8dd3314eb2664f3136e495feb31a"});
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
