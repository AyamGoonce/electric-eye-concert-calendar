(function(){
  "use strict";
  var manifest = Object.freeze({"data":"calendar-data.a71e041505f8a65b.js","sha256":"a71e041505f8a65bb4d7e93a6720e1657ac6f229509c79ed2c8ea56310f5e730","count":2094,"publishedAt":"2026-12-07T23:02:58Z","state":"calendar-state.json","stateSha256":"6d8fea09da022aaa5f3e03ca356c9be3f070a8a6cc894cdcc28969e2edd56247","sourceState":"calendar-source-state.json","sourceStateSha256":"43f13f4f547717333566b71a9ea538fac08d55f34c976d968161a634947148de"});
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
