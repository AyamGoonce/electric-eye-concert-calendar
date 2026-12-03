(function(){
  "use strict";
  var manifest = Object.freeze({"data":"calendar-data.62fcf4a4ddc30d5e.js","sha256":"62fcf4a4ddc30d5ec92b8d831f102d64409254aee947bc8e3c226395cb90eba2","count":2124,"publishedAt":"2026-12-03T12:18:59Z","state":"calendar-state.json","stateSha256":"e3a34198d6bfff9f1168db736706c5e49eb2fd5b1c043e962cbf402903750298","sourceState":"calendar-source-state.json","sourceStateSha256":"69e7c6b850e18bfb3f46c6e1a9a32f4e1dae210067479aa8d4a106503df164c2"});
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
