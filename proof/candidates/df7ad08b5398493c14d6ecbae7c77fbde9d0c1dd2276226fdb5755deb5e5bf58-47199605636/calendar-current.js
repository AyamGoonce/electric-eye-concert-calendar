(function(){
  "use strict";
  var manifest = Object.freeze({"data":"calendar-data.df7ad08b5398493c.js","sha256":"df7ad08b5398493c14d6ecbae7c77fbde9d0c1dd2276226fdb5755deb5e5bf58","count":2128,"publishedAt":"2026-12-03T20:52:07Z","state":"calendar-state.json","stateSha256":"1c9d96a9dca5bb307f0580fc6ac3a0fb7c013952bdc02a41ffa27ae0124346b7","sourceState":"calendar-source-state.json","sourceStateSha256":"16a88e0e56e4de9f4077222636e3fa11a4ab99474c2c0e4d43975291657f3fca"});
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
