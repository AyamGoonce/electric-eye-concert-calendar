(function(){
  "use strict";
  var manifest = Object.freeze({"data":"calendar-data.6c0ead7808667725.js","sha256":"6c0ead7808667725ecfda5c115ce6fbd92d8af934700dfc9c09e8d67312a061a","count":2184,"publishedAt":"2026-12-25T01:26:35Z","state":"calendar-state.json","stateSha256":"11e3a67910b505555bd8cc47b4c8b5704b22825d28db0db4022bdd12cbcd6396","sourceState":"calendar-source-state.json","sourceStateSha256":"a3630077d14199d5f7ccb42e84f6f597b41e64abf3a892fcd215f2986337d390"});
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
