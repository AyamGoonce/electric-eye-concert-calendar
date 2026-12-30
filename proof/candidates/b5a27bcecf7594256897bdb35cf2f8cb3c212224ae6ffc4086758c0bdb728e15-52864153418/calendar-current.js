(function(){
  "use strict";
  var manifest = Object.freeze({"data":"calendar-data.b5a27bcecf759425.js","sha256":"b5a27bcecf7594256897bdb35cf2f8cb3c212224ae6ffc4086758c0bdb728e15","count":2174,"publishedAt":"2026-12-30T23:42:41Z","state":"calendar-state.json","stateSha256":"9edab78cecea4cd04431e1ddfeb5be1135f66c105647da14ab21d6fc1929f60a","sourceState":"calendar-source-state.json","sourceStateSha256":"fd75b4d4b6232d020e26470d3ccc38b26dad3d4f357fa090d706543fbce13fa0"});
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
