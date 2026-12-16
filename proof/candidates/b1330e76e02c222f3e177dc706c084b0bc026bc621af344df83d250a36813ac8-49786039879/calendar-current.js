(function(){
  "use strict";
  var manifest = Object.freeze({"data":"calendar-data.b1330e76e02c222f.js","sha256":"b1330e76e02c222f3e177dc706c084b0bc026bc621af344df83d250a36813ac8","count":2173,"publishedAt":"2026-12-16T11:33:49Z","state":"calendar-state.json","stateSha256":"fe12361af857ec3921b1ccd72d761183c459ed669e296601eb331911a011d9ce","sourceState":"calendar-source-state.json","sourceStateSha256":"e94488bd4b37f575b595c015e627027360a647e086c6ec09414ec0afdbdfa364"});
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
