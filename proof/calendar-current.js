(function(){
  "use strict";
  var manifest = Object.freeze({"data":"calendar-data.a25940e2f8767be0.js","sha256":"a25940e2f8767be0ccbac4789f3ab2960ee7503157537822d6648f52a7a20121","count":2090,"publishedAt":"2026-12-01T12:07:53Z","state":"calendar-state.json","stateSha256":"cc742107c84bb6dc46fa9ddca1e3a27caaaeeb878165625edd40b2914d41588e","sourceState":"calendar-source-state.json","sourceStateSha256":"0169bdc7ed6d6b1d8592f7bf61218977cee2d8ace323d3c0a8cc6d7adc7a347e"});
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
