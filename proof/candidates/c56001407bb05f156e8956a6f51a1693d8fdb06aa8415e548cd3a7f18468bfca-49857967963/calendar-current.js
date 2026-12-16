(function(){
  "use strict";
  var manifest = Object.freeze({"data":"calendar-data.c56001407bb05f15.js","sha256":"c56001407bb05f156e8956a6f51a1693d8fdb06aa8415e548cd3a7f18468bfca","count":2191,"publishedAt":"2026-12-16T17:21:47Z","state":"calendar-state.json","stateSha256":"3782c904ae96797e99967bb92d63945cc74f6775922d9bc8c7484b7f8eb5479b","sourceState":"calendar-source-state.json","sourceStateSha256":"b56fecc2d0472ccf819ca1cc0b74d08f54b538757af62a9ae9c3532064114f9d"});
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
