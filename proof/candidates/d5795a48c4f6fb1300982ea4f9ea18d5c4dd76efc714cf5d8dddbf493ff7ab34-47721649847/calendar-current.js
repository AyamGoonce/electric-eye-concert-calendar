(function(){
  "use strict";
  var manifest = Object.freeze({"data":"calendar-data.d5795a48c4f6fb13.js","sha256":"d5795a48c4f6fb1300982ea4f9ea18d5c4dd76efc714cf5d8dddbf493ff7ab34","count":2075,"publishedAt":"2026-12-07T00:20:17Z","state":"calendar-state.json","stateSha256":"4e4b8e5c8196823ef37b7b74a16d9e8b1a15964084076bd89afaa4b6bf9978aa","sourceState":"calendar-source-state.json","sourceStateSha256":"3b4575e3ec74afd9022e5b8662792d62267c6031bd50f676f86b285f00fb70f3"});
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
