(function(){
  "use strict";
  var manifest = Object.freeze({"data":"calendar-data.d4740ebdee9aeb09.js","sha256":"d4740ebdee9aeb0901c53cd535e6a82d3d534a1601cefeda69aae9470b759a3a","count":2122,"publishedAt":"2026-12-13T13:50:26Z","state":"calendar-state.json","stateSha256":"e32517fba98d6e4ebc811445988ff4f68cfca6ccc31c83cb2752c9d477f96bc9","sourceState":"calendar-source-state.json","sourceStateSha256":"50862e86eb87b6adc2a77bed7939d0224cf6a69cc2e92792dcfc01d197502bad"});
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
