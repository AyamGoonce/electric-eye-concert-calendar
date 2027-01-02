(function(){
  "use strict";
  var manifest = Object.freeze({"data":"calendar-data.decead13fac5b691.js","sha256":"decead13fac5b691a99bc558d4c433c445fe64f7dc80396a847225d2aac0246f","count":2153,"publishedAt":"2027-01-02T06:19:27Z","state":"calendar-state.json","stateSha256":"2f96f539b96b069568b3424f26897b7d7a5b0abced9e5c24ee5fa7fa27e95fca","sourceState":"calendar-source-state.json","sourceStateSha256":"bf37fa8b2fbc1817764b13f6c7177b34f309efaeab18610bce7b1c9df7355bcd"});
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
