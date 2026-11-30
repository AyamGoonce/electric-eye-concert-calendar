(function(){
  "use strict";
  var manifest = Object.freeze({"data":"calendar-data.58f622b88ec7aaab.js","sha256":"58f622b88ec7aaab89610dc6dc742403d64098953a022c5207a69cb91ca5893a","count":2064,"publishedAt":"2026-11-30T10:35:57Z","state":"calendar-state.json","stateSha256":"4ef3ae06c54ef5e1b997152bce11501a4d938e5ff55f49b5020b322b2fb75389","sourceState":"calendar-source-state.json","sourceStateSha256":"d0255972032791521e4dea8f651283183d04b69fa21e1cd1fcd058756a257134"});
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
