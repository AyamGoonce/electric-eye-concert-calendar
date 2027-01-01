(function(){
  "use strict";
  var manifest = Object.freeze({"data":"calendar-data.5a3f2ca618ff7e7b.js","sha256":"5a3f2ca618ff7e7bd1d2329a324e32d98f10bf90f1ef1c26ecc182f00d05c900","count":2157,"publishedAt":"2027-01-01T17:32:41Z","state":"calendar-state.json","stateSha256":"3c0ce396e5696a833015e37d67a074fe435f78af9397ff5fc7796e18dc214800","sourceState":"calendar-source-state.json","sourceStateSha256":"96d393c986c4c5eac1557e60e2276220d9359f4560f2aa1e5be201ad1c64d7ee"});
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
