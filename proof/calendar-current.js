(function(){
  "use strict";
  var manifest = Object.freeze({"data":"calendar-data.70b5da9cee5c16d9.js","sha256":"70b5da9cee5c16d9bb73192af9cc0b5fd2d20abe94a78f2ceef7b3159c48dc52","count":2122,"publishedAt":"2026-12-13T12:20:35Z","state":"calendar-state.json","stateSha256":"bb92b103e345e7985604fcf2dfdd52c54e42989067e636f5dc733a0851f24f3c","sourceState":"calendar-source-state.json","sourceStateSha256":"e9b3d3ddf24fea3e1bf12bae80c6db7c66a99c82e8db4751d704308e136bec2b"});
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
