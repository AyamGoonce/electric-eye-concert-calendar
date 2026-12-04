(function(){
  "use strict";
  var manifest = Object.freeze({"data":"calendar-data.34c3e214bbb648ec.js","sha256":"34c3e214bbb648ec96b5713ce3239b7562340c88aa13608934cc6998b7904eed","count":2140,"publishedAt":"2026-12-04T13:34:03Z","state":"calendar-state.json","stateSha256":"52a8e30af4850c121c0a2fa5332b819097cb799aad32c500cc91e7efd78af2ed","sourceState":"calendar-source-state.json","sourceStateSha256":"2c6def62d11daf65dc5f2e44e3ffa4d7c0fd80024c7b68196e1fc9c51a373a5b"});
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
