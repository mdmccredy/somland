// Everything country-specific for the map engine lives here (rule 5).
window.CFG = {
  country: "Somland",
  officialName: "Somland",
  subtitle: "North Sea, Northwestern Europe",
  capital: "Mayerbvin",
  storageKey: "somland-map-v1",
  // World Bible: local equirectangular, cos(lat) correction, 7.5 map units = 1 km
  projection: { lat0: 54.4, lon0: 6.0, kmPerDeg: 111.32, unitsPerKm: 7.5 },
  units: "metric",
  drivingSide: "right",
  // View limits in map units; zoom out reaches the whole continent
  world: [-12, 42, 32, 72],            // lon0, lat0, lon1, lat1
  minViewKm: 2,                        // narrowest view width
  colors: {
    sea: "#a8d2f2", seaDark: "#1b2a3a",
    land: "#f4f1ea", landDark: "#2b2b2e",
    home: "#f9f6ef", homeDark: "#323236",
    neighborEdge: "#c9c2b8", neighborEdgeDark: "#4a4a4f",
    border: "#a78bb4", borderDark: "#8c7398",
    coast: "#9cc3e0", coastDark: "#3b5874"
  },
  // Map label positions (lon, lat). Real countries are labeled in English.
  countryLabels: [
    { n: "Somland", lon: 6.0, lat: 54.25, rank: 0 },
    { n: "Netherlands", lon: 5.6, lat: 52.45, rank: 1 },
    { n: "Germany", lon: 9.9, lat: 52.6, rank: 1 },
    { n: "Denmark", lon: 9.2, lat: 56.1, rank: 1 },
    { n: "Belgium", lon: 4.6, lat: 50.65, rank: 2 },
    { n: "United Kingdom", lon: -1.6, lat: 53.6, rank: 1 },
    { n: "Norway", lon: 8.6, lat: 60.8, rank: 1 },
    { n: "Sweden", lon: 15.0, lat: 59.0, rank: 1 },
    { n: "Poland", lon: 19.2, lat: 52.1, rank: 1 },
    { n: "France", lon: 2.4, lat: 47.6, rank: 1 }
  ],
  waterLabels: [
    { n: "North Sea", lon: 2.4, lat: 56.4, rank: 0 },
    { n: "Baltic Sea", lon: 18.5, lat: 56.3, rank: 1 }
  ],
  ui: {
    en: {
      zoomIn: "Zoom in", zoomOut: "Zoom out", home: "Show all of Somland",
      theme: "Light or dark", themeAuto: "Auto", themeLight: "Light", themeDark: "Dark",
      lang: "Language", langSoon: "Somlandic is not available yet",
      map: "Map of Somland"
    }
  }
};
