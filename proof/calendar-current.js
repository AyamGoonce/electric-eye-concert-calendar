(function(){
  "use strict";
  var manifest = Object.freeze({"data":"calendar-data.1ba13b7f86ae0b1a.js","sha256":"1ba13b7f86ae0b1a23b7af5cd1b4b8d298d7357222910b6c1c081318e359850e","count":2066,"publishedAt":"2026-11-29T17:56:27Z","state":"calendar-state.json","stateSha256":"5f5232c7b3dad7746312d6c48ae8a585b996d7faca74c9ff3a703655c702d77f","sourceState":"calendar-source-state.json","sourceStateSha256":"0545ea94c55453b2bc17bb114d89cf6b867b2df8b38a0cc7bc3b54d7b98917b6"});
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
