(function(){
  "use strict";
  var manifest = Object.freeze({"data":"calendar-data.5d34cd4aadaa1d26.js","sha256":"5d34cd4aadaa1d262ca2f34f7cec6ee85469f7a4833d6e4a5126023bd735df64","count":2173,"publishedAt":"2026-12-28T11:47:50Z","state":"calendar-state.json","stateSha256":"4a2835784bb06af2ad4e60e0f3e4765183e99b079ab749fb57eaacebae4f914a","sourceState":"calendar-source-state.json","sourceStateSha256":"fae50ca2cdf5c50904a945e9e989811080f2b4598782f548e59f43b154de372f"});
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
