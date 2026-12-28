(function(){
  "use strict";
  var manifest = Object.freeze({"data":"calendar-data.c8ff40e6b8b0b38b.js","sha256":"c8ff40e6b8b0b38b184f8f45c2a025c56260cc9a924eb3c55142f4c4723b2b3b","count":2172,"publishedAt":"2026-12-28T09:59:13Z","state":"calendar-state.json","stateSha256":"a7bf6a245bf29ccf781f6f8b49441db12d03cc9def20c6254924b191c03ff44f","sourceState":"calendar-source-state.json","sourceStateSha256":"69cdf5670df1f65d33868f8d40db8c72544a13c0cb82bd588b45e74ce6d44441"});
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
