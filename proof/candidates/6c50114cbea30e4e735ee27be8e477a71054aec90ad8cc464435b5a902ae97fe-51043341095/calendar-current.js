(function(){
  "use strict";
  var manifest = Object.freeze({"data":"calendar-data.6c50114cbea30e4e.js","sha256":"6c50114cbea30e4e735ee27be8e477a71054aec90ad8cc464435b5a902ae97fe","count":2170,"publishedAt":"2026-12-22T11:20:11Z","state":"calendar-state.json","stateSha256":"33eaeb00556ce9fa7695ff2d1ed1ae7df5fb66c022e0d4de73994138b7ef1394","sourceState":"calendar-source-state.json","sourceStateSha256":"134a0694ba36d1cdf70715fea62169b166a90aa3ccaeaab02f343061fcdfb3e8"});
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
