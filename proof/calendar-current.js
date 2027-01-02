(function(){
  "use strict";
  var manifest = Object.freeze({"data":"calendar-data.ee88c5b8ebabb13f.js","sha256":"ee88c5b8ebabb13fdcb2ddfd7bc78df29b848fc99eca7432b9a9696bf79565b4","count":2161,"publishedAt":"2027-01-02T16:22:14Z","state":"calendar-state.json","stateSha256":"3ef6c40b393fedb2a727750aafe1eb2dd3fc8ff74101c3f3a96f669c83b68a89","sourceState":"calendar-source-state.json","sourceStateSha256":"7f1c02abd0004fa01359953ae9d7a4b041ee90ef89eb1e94d9dab0e32d42c2c8"});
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
