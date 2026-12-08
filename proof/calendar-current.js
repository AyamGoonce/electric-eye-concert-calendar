(function(){
  "use strict";
  var manifest = Object.freeze({"data":"calendar-data.e07edb8d990d2fcf.js","sha256":"e07edb8d990d2fcf6cfbeff621d7a6958aa4fbc01e6a6ef2bfed7eee74573318","count":2104,"publishedAt":"2026-12-08T12:47:06Z","state":"calendar-state.json","stateSha256":"09114e05a0b83fb4ef4dd1ee5c5e7df95e496e6e1a26241d3d27b02f23d010d4","sourceState":"calendar-source-state.json","sourceStateSha256":"743f356a88bb87d7e1f90ad100dd55ecd0ab15c066afe8e516d656035805bbd6"});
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
