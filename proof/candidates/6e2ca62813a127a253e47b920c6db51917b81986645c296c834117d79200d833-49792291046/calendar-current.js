(function(){
  "use strict";
  var manifest = Object.freeze({"data":"calendar-data.6e2ca62813a127a2.js","sha256":"6e2ca62813a127a253e47b920c6db51917b81986645c296c834117d79200d833","count":2167,"publishedAt":"2026-12-16T12:05:01Z","state":"calendar-state.json","stateSha256":"33f11abb7133abe88d30ab5bdbf27e10b4daa53c742eea33efce3859b730bb7a","sourceState":"calendar-source-state.json","sourceStateSha256":"02127335fde6df817ebd983619de0283883dfa313cb16ae52d800fe85883ec2e"});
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
