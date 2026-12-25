(function(){
  "use strict";
  var manifest = Object.freeze({"data":"calendar-data.71ec861ef5f5efec.js","sha256":"71ec861ef5f5efecd47184b7f01afaba3dc953ff67fd96a3816892528f7e8c10","count":2184,"publishedAt":"2026-12-25T09:02:01Z","state":"calendar-state.json","stateSha256":"a702d7e336626b2b110d2a39b1131f9dd7ddec7ab78bacdd5af3917c939d1c08","sourceState":"calendar-source-state.json","sourceStateSha256":"0aa93efe4635344f0f52fe3c0b9625f94e4fdaf6f711882ebae6ffd931670acf"});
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
