(function(){
  "use strict";
  var manifest = Object.freeze({"data":"calendar-data.a29f4c90f020ea61.js","sha256":"a29f4c90f020ea61777371e1969a0ca074f5e75916180e5ebc4e4ad67b8df903","count":2167,"publishedAt":"2026-12-22T10:25:10Z","state":"calendar-state.json","stateSha256":"35d4d8f8799d8420a663a95bf9f710513ee714cd680dac5b19a5524bfe73a254","sourceState":"calendar-source-state.json","sourceStateSha256":"d47a97461dc3b9e49505300993d4e3188e19a5b9d94cc55e8b7474b4841cca05"});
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
