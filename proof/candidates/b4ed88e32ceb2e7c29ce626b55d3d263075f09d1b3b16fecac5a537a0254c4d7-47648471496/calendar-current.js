(function(){
  "use strict";
  var manifest = Object.freeze({"data":"calendar-data.b4ed88e32ceb2e7c.js","sha256":"b4ed88e32ceb2e7c29ce626b55d3d263075f09d1b3b16fecac5a537a0254c4d7","count":2092,"publishedAt":"2026-12-06T12:18:37Z","state":"calendar-state.json","stateSha256":"086282709039365c91bc3727339942e6110024ca9b91967248944bf22a2586f2","sourceState":"calendar-source-state.json","sourceStateSha256":"5d5d38fd848fc8485cbe0657bba0e1a49b3d639ef88bbab9198863663973608e"});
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
