(function(){
  "use strict";
  var manifest = Object.freeze({"data":"calendar-data.af16d1968b8c23f7.js","sha256":"af16d1968b8c23f7b17d7d036afeed133c02117fb0ade82ce82b9f8b1808d1eb","count":2171,"publishedAt":"2026-12-20T05:13:26Z","state":"calendar-state.json","stateSha256":"634cb80a495d3340daded7da489c8ce6b8ef377c75908ea7ec4571d0e067d893","sourceState":"calendar-source-state.json","sourceStateSha256":"d9c859004e19af3acb0207e785abae0156f42940564be78850374a612f9b17c6"});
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
