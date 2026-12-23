(function(){
  "use strict";
  var manifest = Object.freeze({"data":"calendar-data.550890693a5f628a.js","sha256":"550890693a5f628aa69f183ef210e669c9aefce8bbae1fa4ae950d3b1c29451e","count":2167,"publishedAt":"2026-12-23T01:37:05Z","state":"calendar-state.json","stateSha256":"2c83aa5466be725ab54554b4f5fea107115fa0ab1587a0064455e52a464df011","sourceState":"calendar-source-state.json","sourceStateSha256":"ea53b7de4a5dfb4b61b18e725c2892c2c0e37b48615e76a782171bbe638c83d1"});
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
