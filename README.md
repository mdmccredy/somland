# Somland

Somland is a fictional constitutional monarchy on the North Sea, set into the real world between the Netherlands, Germany and Denmark.

- `map/`: the interactive map (the same files are used for the Claude artifact)
- `tools/map/`: re-runnable generators (trace, placement, base data, pre-publish check)
- `src/`: source data (Max's hand-drawn map, traced outline, Natural Earth extract, check screenshots)

Rebuild the map from scratch:

```
python3 tools/map/fetch_natural_earth.py
python3 tools/map/trace_outline.py
python3 tools/map/place_outline.py
python3 tools/map/build_base.py
python3 tools/map/check_map.py
```

Canon lives in the Somland World Bible. Changes are logged in the Somland Update Log.

Real-world map data: Natural Earth (public domain).

## Draft roads and Mayerbvin (12/28/2026, not canon)

- `tools/map/roads_def.py`: route definitions (A = Autobaon motorway, Rx/Rn = Riksveg).
- `tools/map/build_roads.py`: smooths routes, finds exits, interchanges and shields -> `src/roads/roads.json`.
- `tools/map/build_city.py`: Mayerbvin streets and MBV airport -> `src/roads/city.json`.
- `tools/map/merge_map.py`: merges both into the live Aurora-template map -> `src/build/`, copied to `map_live/`.
Run in that order. The live map is the Somland Map artifact; `src/live/` holds the copy it was built from.

## Road network v2 and town streets (12/28/2026, not canon)

Run in order: `tools/map/net.py` (motorways, Riksveg, country roads, islands, ferries, exits, shields -> src/roads/net.json),
`tools/map/cities.py` (tensor-field streets for every town, parks, woods, built-up areas -> src/roads/cities.json; needs numba),
`tools/map/merge_map.py` (writes src/build/, copied to map_live/). Previews: preview_net.py, preview_city.py.
