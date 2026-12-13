(function(){
  "use strict";
  var manifest = Object.freeze({"data":"calendar-data.d5baa45e871a8c4f.js","sha256":"d5baa45e871a8c4fdac9b5911e574a341004ba2652cf6e3c865c6edbfab7e85d","count":2121,"publishedAt":"2026-12-13T15:32:51Z","state":"calendar-state.json","stateSha256":"545d1c28504f4f100e0eccd7b08750e076137c24888aa760a3c4677a102f6078","sourceState":"calendar-source-state.json","sourceStateSha256":"d9ed2fae90f3b819e35253c2cab7062d2e03017628fee1f69f45734aceeae983"});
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
