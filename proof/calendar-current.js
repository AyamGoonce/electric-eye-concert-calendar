(function(){
  "use strict";
  var manifest = Object.freeze({"data":"calendar-data.79fa294c5a380f61.js","sha256":"79fa294c5a380f61e67c96fb0b3071cc16694be217d84c0553c05b9a0836c0cb","count":2199,"publishedAt":"2026-12-18T11:36:35Z","state":"calendar-state.json","stateSha256":"aab159ace5910c74fbd1dd8c152e7b1e8cff5c7f29ae028139cb56b71f2c6699","sourceState":"calendar-source-state.json","sourceStateSha256":"dd18e51f49c5313c6897de87626e2a1b54b94ba50d35d77e5cc33776db908a6a"});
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
