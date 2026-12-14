(function(){
  "use strict";
  var manifest = Object.freeze({"data":"calendar-data.44319083cb99f74d.js","sha256":"44319083cb99f74d799b185b770eee6f8ba3077b5474e672cdcdc880d168b536","count":2131,"publishedAt":"2026-12-14T13:19:32Z","state":"calendar-state.json","stateSha256":"5fa645cb7ca058d761aa4d0b2b8f539b5b4c569a9ba8de97de7010d523ef604f","sourceState":"calendar-source-state.json","sourceStateSha256":"390de6704748da195c8249799712ac5f22eca503c14174835a8c22e910dd098e"});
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
