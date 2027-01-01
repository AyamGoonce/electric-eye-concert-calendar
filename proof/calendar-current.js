(function(){
  "use strict";
  var manifest = Object.freeze({"data":"calendar-data.0fc179daa5057d45.js","sha256":"0fc179daa5057d45f6178cccf0ffab4d8076192bf262192514e28c4ac804de41","count":2156,"publishedAt":"2027-01-01T07:07:24Z","state":"calendar-state.json","stateSha256":"ad821ad262d716dbbc78aa3d4e7c49542cba45500400c5eb098860d9490a920f","sourceState":"calendar-source-state.json","sourceStateSha256":"b555be39f885b4a5adfa07d4b347bdef82409450a65c0d34dc8e3d4a15964b2c"});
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
