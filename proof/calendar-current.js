(function(){
  "use strict";
  var manifest = Object.freeze({"data":"calendar-data.69c98f8822df0b68.js","sha256":"69c98f8822df0b680d88362058df9b19e896645cc570db5e11edf3361bc87587","count":2138,"publishedAt":"2026-12-15T08:38:42Z","state":"calendar-state.json","stateSha256":"3bf734dc929c63fb443bc382e8a357e343304fcf033bdb8752310dae58aa44db","sourceState":"calendar-source-state.json","sourceStateSha256":"5841a77b729b25ea5533bae389f23d39114fed198e18e5eaaf17cd38d082bc57"});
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
