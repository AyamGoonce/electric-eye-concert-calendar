(function(){
  "use strict";
  var manifest = Object.freeze({"data":"calendar-data.d552e9bd6b26949e.js","sha256":"d552e9bd6b26949e14d39f8bac17130b1c9cfcbdb8d0b954087b1584e3cb5eea","count":2176,"publishedAt":"2026-12-27T19:52:55Z","state":"calendar-state.json","stateSha256":"bd28117974e026d83eeff7d78469057f61188eca92516625bcaa171fb72391dd","sourceState":"calendar-source-state.json","sourceStateSha256":"b6891eb9a27577162b471f8024ea9adaa53b3cdc892ead6b878dd5acc13fe05a"});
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
