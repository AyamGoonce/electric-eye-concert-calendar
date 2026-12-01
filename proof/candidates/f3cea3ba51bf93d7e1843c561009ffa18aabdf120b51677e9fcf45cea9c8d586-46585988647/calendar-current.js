(function(){
  "use strict";
  var manifest = Object.freeze({"data":"calendar-data.f3cea3ba51bf93d7.js","sha256":"f3cea3ba51bf93d7e1843c561009ffa18aabdf120b51677e9fcf45cea9c8d586","count":2073,"publishedAt":"2026-12-01T05:51:40Z","state":"calendar-state.json","stateSha256":"4ab7e747f17c06930ad07ee6748890444251a7310244f800ed37f74e334076f6","sourceState":"calendar-source-state.json","sourceStateSha256":"718d9e2862415f7493d8e1a53cfa73d0777ceeac147594d141146dd9e0591f54"});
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
