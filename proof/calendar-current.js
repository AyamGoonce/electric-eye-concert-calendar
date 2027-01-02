(function(){
  "use strict";
  var manifest = Object.freeze({"data":"calendar-data.53a129890a6febd4.js","sha256":"53a129890a6febd4c962a4415356f033edc050ab5e31904e7bcc0a4dc407c468","count":2160,"publishedAt":"2027-01-02T14:03:36Z","state":"calendar-state.json","stateSha256":"5b650d573344d0a9df490e9f8496f44a601d0d546566e5dafe05e4a14982064a","sourceState":"calendar-source-state.json","sourceStateSha256":"1c6ba2481168aa8359d9cf54df8751e966a5a2ef442675119755c922aadda51c"});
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
