(function(){
  "use strict";
  var manifest = Object.freeze({"data":"calendar-data.e84a3489db6e0eed.js","sha256":"e84a3489db6e0eed1550db2099bba1701707065d765625f04b4c483f3efcb845","count":2168,"publishedAt":"2026-12-23T07:51:43Z","state":"calendar-state.json","stateSha256":"83b2d07e36313e8dc5b1f6c2ab503d04fa2fb7ffa00b2f6a39f92e44ce35b127","sourceState":"calendar-source-state.json","sourceStateSha256":"d84e6fb814b3c2da070d1c9fbf15fb6ab1c4147ba0ca7fdd31e97dc54d8ac55e"});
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
