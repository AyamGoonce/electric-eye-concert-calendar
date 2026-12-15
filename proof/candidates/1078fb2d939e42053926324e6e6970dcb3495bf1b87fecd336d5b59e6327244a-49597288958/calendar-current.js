(function(){
  "use strict";
  var manifest = Object.freeze({"data":"calendar-data.1078fb2d939e4205.js","sha256":"1078fb2d939e42053926324e6e6970dcb3495bf1b87fecd336d5b59e6327244a","count":2170,"publishedAt":"2026-12-15T17:03:32Z","state":"calendar-state.json","stateSha256":"e19dcb410f495365b74aaa453ffb572803113802582a88079f1919b55aaa93cd","sourceState":"calendar-source-state.json","sourceStateSha256":"89b20454d1c27d85ed65063b4145605c5a993860765a2f91586278cfc680638b"});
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
