(function(){
  "use strict";
  var manifest = Object.freeze({"data":"calendar-data.3f676a9a31cc53b3.js","sha256":"3f676a9a31cc53b3f69e4596d82166708e30ea65f4a282ac8d8b8de54ba3f2b1","count":2165,"publishedAt":"2026-12-31T06:40:00Z","state":"calendar-state.json","stateSha256":"960db9cf11850dc7a96ede6bf66dd4a6b3721560e75b6c48484191ae768a210d","sourceState":"calendar-source-state.json","sourceStateSha256":"673557544e0fb137a37202db005578274024b844067e2de0cdbb2d418667d853"});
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
