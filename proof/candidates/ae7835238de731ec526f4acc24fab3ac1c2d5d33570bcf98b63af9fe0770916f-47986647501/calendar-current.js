(function(){
  "use strict";
  var manifest = Object.freeze({"data":"calendar-data.ae7835238de731ec.js","sha256":"ae7835238de731ec526f4acc24fab3ac1c2d5d33570bcf98b63af9fe0770916f","count":2081,"publishedAt":"2026-12-08T04:27:43Z","state":"calendar-state.json","stateSha256":"124ff9e549c3f49efd1371da77f3db2ebbb35a55bb228a50d4963abb132cde51","sourceState":"calendar-source-state.json","sourceStateSha256":"2f90f1132d8ee46d522ec844c782d40f5636f355be012fa63dc7e3633436c32b"});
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
