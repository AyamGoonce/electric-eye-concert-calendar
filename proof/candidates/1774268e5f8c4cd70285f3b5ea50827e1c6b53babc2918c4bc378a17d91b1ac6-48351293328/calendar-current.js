(function(){
  "use strict";
  var manifest = Object.freeze({"data":"calendar-data.1774268e5f8c4cd7.js","sha256":"1774268e5f8c4cd70285f3b5ea50827e1c6b53babc2918c4bc378a17d91b1ac6","count":2142,"publishedAt":"2026-12-09T16:37:27Z","state":"calendar-state.json","stateSha256":"c125128e0292550cfa99057d5f82be2a421d8929e0840395349c4239cd724c7b","sourceState":"calendar-source-state.json","sourceStateSha256":"2f9b02efb0898c500d73c672932faa4945ffff71fffd416b5016d38df6f7616c"});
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
