(function(){
  "use strict";
  var manifest = Object.freeze({"data":"calendar-data.822a3b8c6813205d.js","sha256":"822a3b8c6813205d6a2ef0d47fcf0ee0a35aa64771cc3c18e4d2c07347610d6c","count":2155,"publishedAt":"2026-12-09T21:15:10Z","state":"calendar-state.json","stateSha256":"d5b6c086594b1217cfa38732b3cba1b4606d5df7a43c30ad37b8f99873ff4c2b","sourceState":"calendar-source-state.json","sourceStateSha256":"7370d5c0907f39b15864ef69baf64db9a33a0a5ff73fba8b2efd73675722d014"});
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
