(function(){
  "use strict";
  var manifest = Object.freeze({"data":"calendar-data.5bd7ee660a0ef2ae.js","sha256":"5bd7ee660a0ef2aeb26bae151f451ecdff7dd175fe447199ba35c5475938e0a0","count":2163,"publishedAt":"2026-12-21T01:47:12Z","state":"calendar-state.json","stateSha256":"b10b44f0d40544d0600dc57303f8bf59d3f83a85820bac0b5030f808b71353c7","sourceState":"calendar-source-state.json","sourceStateSha256":"74de0a55278b05439f7d1cfc6ce999be78f8dbb2d716fe269f76a9ebb150c976"});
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
