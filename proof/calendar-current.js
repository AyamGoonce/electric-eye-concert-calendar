(function(){
  "use strict";
  var manifest = Object.freeze({"data":"calendar-data.0c2629fd726b0245.js","sha256":"0c2629fd726b02451dc085645427ca348a27776f7c60d361cc951831ecec167d","count":2176,"publishedAt":"2026-12-19T23:54:40Z","state":"calendar-state.json","stateSha256":"ac81a7cf073c8f5ba963ca7d4a13155a82e464f9ae3702bf7c0b12f57ff492da","sourceState":"calendar-source-state.json","sourceStateSha256":"d801347eb21acaeea24282185545fad9f3e5e4825a4294d1580a02884ebfd2c9"});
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
