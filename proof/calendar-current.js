(function(){
  "use strict";
  var manifest = Object.freeze({"data":"calendar-data.751007a108659652.js","sha256":"751007a108659652a6f6f7ae3fdc67a7c86f5c43abf7f7104df0b0b20d64d102","count":2194,"publishedAt":"2026-12-16T19:19:15Z","state":"calendar-state.json","stateSha256":"038bc54dd897febeb280d82a3ed1fd4ceafa07a63ae0ec1bc071e93f63749545","sourceState":"calendar-source-state.json","sourceStateSha256":"792ff08b9ab22c498657fc58d6bf1b632a6e0db024a08fb0e6df9beef4400186"});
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
