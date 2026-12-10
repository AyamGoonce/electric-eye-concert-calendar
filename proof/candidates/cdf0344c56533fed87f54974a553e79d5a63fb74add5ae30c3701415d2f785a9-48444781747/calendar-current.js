(function(){
  "use strict";
  var manifest = Object.freeze({"data":"calendar-data.cdf0344c56533fed.js","sha256":"cdf0344c56533fed87f54974a553e79d5a63fb74add5ae30c3701415d2f785a9","count":2133,"publishedAt":"2026-12-10T01:01:32Z","state":"calendar-state.json","stateSha256":"235235b8251a86ef79b15f48f8199ad5d05418efdaf43882a0258dd03f346fa0","sourceState":"calendar-source-state.json","sourceStateSha256":"6ca7a1d151b4397c32effb3af5eef7e01db5597ed724e37034fdc56947f61e6b"});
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
