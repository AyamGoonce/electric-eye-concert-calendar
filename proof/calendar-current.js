(function(){
  "use strict";
  var manifest = Object.freeze({"data":"calendar-data.30e3814c047b9c8b.js","sha256":"30e3814c047b9c8bfd5c898b2874ac241605ca4fae5f60d19bcd1d1c3fa2c1fc","count":2153,"publishedAt":"2026-12-15T12:03:47Z","state":"calendar-state.json","stateSha256":"cda8df2e44922f863c0570604e77fdd0343ec1b6e22393e53d6d6cd4a5b16ffd","sourceState":"calendar-source-state.json","sourceStateSha256":"30683ad565e31d085b723e1188594dd28a0d87eb26a69e270615e444313f4200"});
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
