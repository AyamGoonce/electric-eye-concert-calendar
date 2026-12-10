(function(){
  "use strict";
  var manifest = Object.freeze({"data":"calendar-data.4333fca09717e09a.js","sha256":"4333fca09717e09abe4bb83323bdbea0251615471afc76810d489de893af96ab","count":2181,"publishedAt":"2026-12-10T11:51:46Z","state":"calendar-state.json","stateSha256":"2c7b15e74edd2dc5a455903460728a843b04e33a758d43e298ce48f6bea2ade4","sourceState":"calendar-source-state.json","sourceStateSha256":"8d7967974001c41a5fe845ab0657b15afebeac2697dbaf7e6d3ee3780bfb5aed"});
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
