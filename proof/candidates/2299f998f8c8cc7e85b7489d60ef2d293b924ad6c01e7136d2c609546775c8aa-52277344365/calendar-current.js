(function(){
  "use strict";
  var manifest = Object.freeze({"data":"calendar-data.2299f998f8c8cc7e.js","sha256":"2299f998f8c8cc7e85b7489d60ef2d293b924ad6c01e7136d2c609546775c8aa","count":2172,"publishedAt":"2026-12-28T10:43:13Z","state":"calendar-state.json","stateSha256":"01b9208435aa6ec32fa79ee5aac12312ac74a3e8034196084756b3740065bfc2","sourceState":"calendar-source-state.json","sourceStateSha256":"d5318af35fc186ecb97ac92596319c18a448c23f2e9466768461b1cd281fc9ed"});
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
