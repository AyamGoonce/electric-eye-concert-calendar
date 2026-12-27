(function(){
  "use strict";
  var manifest = Object.freeze({"data":"calendar-data.6894539780483975.js","sha256":"6894539780483975435394cac92c4703a578e679dace7cd9074878b484726842","count":2178,"publishedAt":"2026-12-27T05:57:48Z","state":"calendar-state.json","stateSha256":"b3a455e6f02c24f39268e9a60fc5e15b659239d3ddb1c7eedf3e056942bf8a60","sourceState":"calendar-source-state.json","sourceStateSha256":"2d364089172013a34fce47d0b3f0ac73de423a4bf017a5f7522143861e7588a3"});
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
