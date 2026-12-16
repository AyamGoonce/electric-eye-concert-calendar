(function(){
  "use strict";
  var manifest = Object.freeze({"data":"calendar-data.e5aea24f8b12c116.js","sha256":"e5aea24f8b12c116247ea242458ca8e1bb9723b87e26afb88dd1490294df9d83","count":2193,"publishedAt":"2026-12-16T20:16:03Z","state":"calendar-state.json","stateSha256":"dc2f991d59ae8d2dc7be5668300cee025dfbe98e7561c90a3c6ab0180fab97d1","sourceState":"calendar-source-state.json","sourceStateSha256":"f20b411558b6b3342e830fd6f7542c95e067cfddc7daae32e14d389a9d076b75"});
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
