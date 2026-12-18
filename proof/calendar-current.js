(function(){
  "use strict";
  var manifest = Object.freeze({"data":"calendar-data.ece27018640ba8c7.js","sha256":"ece27018640ba8c7cc9c67acfd2f8841f3666718909050c46c1d2d9fdfb639c0","count":2189,"publishedAt":"2026-12-18T00:43:27Z","state":"calendar-state.json","stateSha256":"232dc2c4c6a89a35fec2e997f1d01d9161dbac0d309c673ab74ca81a112f8711","sourceState":"calendar-source-state.json","sourceStateSha256":"92d824fd26fd013c459d3eda10c46b591e4439005bf248d6486e2af194a96e0e"});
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
