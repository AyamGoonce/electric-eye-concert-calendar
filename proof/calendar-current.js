(function(){
  "use strict";
  var manifest = Object.freeze({"data":"calendar-data.c71efbde8844e5b4.js","sha256":"c71efbde8844e5b47a482c4286585fe1ff4b142b19d8e6cc159f7ce545e72b38","count":2131,"publishedAt":"2026-12-02T21:12:59Z","state":"calendar-state.json","stateSha256":"634387ee750bf73d6a60c5ef3a4f7403cfe1346c84c1bbe59cc6790cf0819791","sourceState":"calendar-source-state.json","sourceStateSha256":"c0a64eb0d852e63c2fc7e225883aab5020f157f209365772d0f7cab1f626bae5"});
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
