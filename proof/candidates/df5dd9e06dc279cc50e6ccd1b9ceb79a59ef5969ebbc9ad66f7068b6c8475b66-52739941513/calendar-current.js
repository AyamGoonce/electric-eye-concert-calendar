(function(){
  "use strict";
  var manifest = Object.freeze({"data":"calendar-data.df5dd9e06dc279cc.js","sha256":"df5dd9e06dc279cc50e6ccd1b9ceb79a59ef5969ebbc9ad66f7068b6c8475b66","count":2156,"publishedAt":"2026-12-30T11:31:15Z","state":"calendar-state.json","stateSha256":"c5b92ee281377641e05bb6b2be79e907abc12b4ffb9025c03c17c5749b530dde","sourceState":"calendar-source-state.json","sourceStateSha256":"c30745559c0ae7d33603db95bab9d7981a535f08dc3a6ef326dc776c70694f50"});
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
