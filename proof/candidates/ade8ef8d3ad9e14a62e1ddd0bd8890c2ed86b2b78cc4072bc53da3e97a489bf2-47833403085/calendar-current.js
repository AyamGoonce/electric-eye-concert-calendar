(function(){
  "use strict";
  var manifest = Object.freeze({"data":"calendar-data.ade8ef8d3ad9e14a.js","sha256":"ade8ef8d3ad9e14a62e1ddd0bd8890c2ed86b2b78cc4072bc53da3e97a489bf2","count":2082,"publishedAt":"2026-12-07T13:42:30Z","state":"calendar-state.json","stateSha256":"55e1aeff30696a4e9f1a98193e002cf5839217dd911acfc0c6d1bd7d39a3070f","sourceState":"calendar-source-state.json","sourceStateSha256":"a46568f5fe33182bef3324b867401a22e70bd16ce74472bbca9587d02d49ad9e"});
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
