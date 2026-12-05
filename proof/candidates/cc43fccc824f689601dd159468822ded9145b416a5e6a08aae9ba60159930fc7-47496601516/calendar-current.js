(function(){
  "use strict";
  var manifest = Object.freeze({"data":"calendar-data.cc43fccc824f6896.js","sha256":"cc43fccc824f689601dd159468822ded9145b416a5e6a08aae9ba60159930fc7","count":2121,"publishedAt":"2026-12-05T07:57:40Z","state":"calendar-state.json","stateSha256":"82206bd90f614a4f1ba51fb6984251549cc38fba012d2cfa4819b50da1d3ad24","sourceState":"calendar-source-state.json","sourceStateSha256":"5cb6652f73c7c45b3811d5b2a8321ceae988e00ef651ab32865f27b3ab636b77"});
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
