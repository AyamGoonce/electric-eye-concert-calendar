(function(){
  "use strict";
  var manifest = Object.freeze({"data":"calendar-data.6da3ff0e057246c5.js","sha256":"6da3ff0e057246c5e92842e1a65737e9a52b01c5a2335c79015be19cf1dffbf8","count":2194,"publishedAt":"2026-12-17T13:20:14Z","state":"calendar-state.json","stateSha256":"f60a0d4f27376d0d512b61f7f872b265618864d32234cb03384d53ee383e497a","sourceState":"calendar-source-state.json","sourceStateSha256":"0a7e4523cb4757fe59c8765673859ff9141093d6bd0787eac04c3e6a216520ba"});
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
