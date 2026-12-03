(function(){
  "use strict";
  var manifest = Object.freeze({"data":"calendar-data.11fdd2af693970b3.js","sha256":"11fdd2af693970b389ea749844907fa6061d6694b2a1a37fee796ce29305ab2b","count":2121,"publishedAt":"2026-12-03T22:11:58Z","state":"calendar-state.json","stateSha256":"c502ee156b1f789ee9d4460a39a292d06710bc30172c403a3d9d214541920289","sourceState":"calendar-source-state.json","sourceStateSha256":"9370aa39ee5b5c051078eac4918faa893a3e41c4a2f9508e82e80af6c85e69c1"});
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
