(function(){
  "use strict";
  var manifest = Object.freeze({"data":"calendar-data.573f40378e4095fa.js","sha256":"573f40378e4095fa0f1c94307a82625d478b1906697ad22abcc20a13879c0801","count":2091,"publishedAt":"2026-12-07T22:39:31Z","state":"calendar-state.json","stateSha256":"4952315f09b79b2968e8a1c8fe1716ca6660a03f778829da5dea0baf26017d38","sourceState":"calendar-source-state.json","sourceStateSha256":"c535a87b19cdd779272c36ceb0c5b2194104d4b42996e20954844b0448434352"});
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
