(function(){
  "use strict";
  var manifest = Object.freeze({"data":"calendar-data.3ea8fa1e87606a3c.js","sha256":"3ea8fa1e87606a3c5aaa5caca4597845b6edeb4cc8d941884b3888328cced95a","count":2211,"publishedAt":"2026-12-18T22:07:17Z","state":"calendar-state.json","stateSha256":"b3b65f00fa1ed623e76bdeb0fc96c38f6cb2508792eb12cbb58861f200d11276","sourceState":"calendar-source-state.json","sourceStateSha256":"9abf39e2ec63eb0074d75c4be98cd2ca0417e9e895680f80a4f5d84f5468e9e2"});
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
