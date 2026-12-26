(function(){
  "use strict";
  var manifest = Object.freeze({"data":"calendar-data.b3a9bcc349d3c7bd.js","sha256":"b3a9bcc349d3c7bdd8fc73844228f62f8cd94802b7edecca3ae8700f4ce9fcb0","count":2184,"publishedAt":"2026-12-26T01:18:32Z","state":"calendar-state.json","stateSha256":"ce44b0c6b7e8bfb826c6f9d4df76ae06d9d0edbb34cc96c483a7da140a3f74d3","sourceState":"calendar-source-state.json","sourceStateSha256":"485474a25c41cd8d3f0b5c2e1ce3f41eb9e94c8f6e6f0a796ba2df7e534e40be"});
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
