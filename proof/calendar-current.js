(function(){
  "use strict";
  var manifest = Object.freeze({"data":"calendar-data.050071404c0eef67.js","sha256":"050071404c0eef67bc176dcf9afdf009e1d29474c0cdf58bb919563774181545","count":2095,"publishedAt":"2026-12-02T02:52:17Z","state":"calendar-state.json","stateSha256":"249ba462b0698f45940895d0d03198b93587ff9b0d1bf43bfef6f203cca451dd","sourceState":"calendar-source-state.json","sourceStateSha256":"85dd3ae92b2bde969106b0571d5f7e75b5336a77d8e66e758434d5ca2a146dd6"});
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
