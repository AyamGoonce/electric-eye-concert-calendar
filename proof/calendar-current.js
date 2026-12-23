(function(){
  "use strict";
  var manifest = Object.freeze({"data":"calendar-data.787a2a3cca478007.js","sha256":"787a2a3cca478007d9c6dc0013b00ef0319ac6ba2a944fa85bab7fab8536d98d","count":2172,"publishedAt":"2026-12-23T19:05:49Z","state":"calendar-state.json","stateSha256":"37945b02e58a14fc6c86357da35695a42f40e90a2af5cf87c8d2d80873fe4e90","sourceState":"calendar-source-state.json","sourceStateSha256":"d793c704678b3ad13d4052f4dca3ea884b34399b25dc7d4d7ba6fb41e5513652"});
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
