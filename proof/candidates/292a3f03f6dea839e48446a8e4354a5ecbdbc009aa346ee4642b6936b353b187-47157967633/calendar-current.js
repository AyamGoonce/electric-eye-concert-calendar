(function(){
  "use strict";
  var manifest = Object.freeze({"data":"calendar-data.292a3f03f6dea839.js","sha256":"292a3f03f6dea839e48446a8e4354a5ecbdbc009aa346ee4642b6936b353b187","count":2131,"publishedAt":"2026-12-03T17:04:18Z","state":"calendar-state.json","stateSha256":"be57aad488d84465d630ec2531f5b980e57130400b47dc37cbee91d79a3fb82b","sourceState":"calendar-source-state.json","sourceStateSha256":"a771f21d2486230bea304ff896f7d3bdf170af53c74f29c05dff638d31cc1452"});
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
