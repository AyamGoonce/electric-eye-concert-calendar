(function(){
  "use strict";
  var manifest = Object.freeze({"data":"calendar-data.264f7953781f22cc.js","sha256":"264f7953781f22cca93c6787433875717e829c190a3f824960b7ba191d475d11","count":2185,"publishedAt":"2026-12-24T21:57:49Z","state":"calendar-state.json","stateSha256":"bb13315397f0c928c2b94a62386c4c939751a21c6ebeb4368185b9c2b3059641","sourceState":"calendar-source-state.json","sourceStateSha256":"3fcc24c35c1309fd0e0aa4f12d17f5ad66bb73b6b9d04361db79139e628d554f"});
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
