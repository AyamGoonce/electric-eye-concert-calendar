(function(){
  "use strict";
  var manifest = Object.freeze({"data":"calendar-data.3a086936d1fcf541.js","sha256":"3a086936d1fcf5416c77a2ced85c13aa0e980381210bfe729f802091c3b36b88","count":2118,"publishedAt":"2026-12-03T23:32:07Z","state":"calendar-state.json","stateSha256":"9f6d26dae38c38f9bfa62b861500ee80b4016f3991b63e0dab930c30171fc35c","sourceState":"calendar-source-state.json","sourceStateSha256":"4f940f212edb356d8f7631f6f9dbba91dd26e84928a5c42f69f7d6f9ba311693"});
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
