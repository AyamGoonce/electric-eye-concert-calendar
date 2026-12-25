(function(){
  "use strict";
  var manifest = Object.freeze({"data":"calendar-data.2b669bbd60be50a2.js","sha256":"2b669bbd60be50a2c74a2ad1f221a05975f9f28e82e9db99f7ff4cde46a01a0c","count":2186,"publishedAt":"2026-12-25T18:48:56Z","state":"calendar-state.json","stateSha256":"43267e1be5a1fe2d6d414860c2ff6f60c9f4fc3f5c6027f76e071a3d282fb15a","sourceState":"calendar-source-state.json","sourceStateSha256":"57b8a2fb951dd3a10eee0db3da9304be4912c04b6a2c349cfe83d1891e08caa9"});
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
