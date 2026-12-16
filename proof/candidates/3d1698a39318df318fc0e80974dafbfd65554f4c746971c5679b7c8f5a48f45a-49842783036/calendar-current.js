(function(){
  "use strict";
  var manifest = Object.freeze({"data":"calendar-data.3d1698a39318df31.js","sha256":"3d1698a39318df318fc0e80974dafbfd65554f4c746971c5679b7c8f5a48f45a","count":2182,"publishedAt":"2026-12-16T16:12:31Z","state":"calendar-state.json","stateSha256":"447185389e4870764801fa620d19ecb874b3106c0e6910fbb4a7387f2642660a","sourceState":"calendar-source-state.json","sourceStateSha256":"7792d326f9436aa28813a97474decc5b389c1000a994c140e93e44bc1d426b97"});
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
