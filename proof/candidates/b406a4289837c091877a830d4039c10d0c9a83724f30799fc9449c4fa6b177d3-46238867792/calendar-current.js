(function(){
  "use strict";
  var manifest = Object.freeze({"data":"calendar-data.b406a4289837c091.js","sha256":"b406a4289837c091877a830d4039c10d0c9a83724f30799fc9449c4fa6b177d3","count":2063,"publishedAt":"2026-11-29T07:38:07Z","state":"calendar-state.json","stateSha256":"c7b0165ef7a27609a9a7478a7dcfa658bd30524f0a1f5d92192374f775b1226c","sourceState":"calendar-source-state.json","sourceStateSha256":"47b08dd51595bddbf936438a67193995844230187ceca3d206713624ef4173cb"});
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
