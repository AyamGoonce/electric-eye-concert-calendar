(function(){
  "use strict";
  var manifest = Object.freeze({"data":"calendar-data.b77346df2ea898af.js","sha256":"b77346df2ea898afc3a6526578f1375524b6097c99bf7f7aa4e4a5ac0932c546","count":2113,"publishedAt":"2026-12-14T05:40:34Z","state":"calendar-state.json","stateSha256":"d4547c5220b540c6d3e7107ca3b426fe6082d4b012a206f336e1840440144b3f","sourceState":"calendar-source-state.json","sourceStateSha256":"5f0e982c482eef9418722fc17f68fc37f6314dda5becdb1f4d11a09fbbe2ba05"});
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
