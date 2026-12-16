(function(){
  "use strict";
  var manifest = Object.freeze({"data":"calendar-data.e5a92b47b57753e2.js","sha256":"e5a92b47b57753e26af3080a6badfc413ae78b552d161bc7fe98709f754c114f","count":2160,"publishedAt":"2026-12-16T11:04:13Z","state":"calendar-state.json","stateSha256":"b860055487f2045588a53a6fec1aae60dd952cc352f1ece4acfa9672d40b658e","sourceState":"calendar-source-state.json","sourceStateSha256":"21c9a4436581b11ef3d87947ce689065c58cc33c576c68a4cdef9302fd0724c5"});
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
