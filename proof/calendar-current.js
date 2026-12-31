(function(){
  "use strict";
  var manifest = Object.freeze({"data":"calendar-data.fcc6acc2384bf6f6.js","sha256":"fcc6acc2384bf6f65b5953022b29458fe9385a9808f270c5bfcf07386c338a78","count":2165,"publishedAt":"2026-12-31T15:41:03Z","state":"calendar-state.json","stateSha256":"43d0387697a611b2521a49c3b31bfe0b838904ef14d2fe47395caf049a7218a1","sourceState":"calendar-source-state.json","sourceStateSha256":"9091c6fb2ff4821909b4bbb228d82fde2fe59ae75aef3c2972afda2b9fbf8370"});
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
