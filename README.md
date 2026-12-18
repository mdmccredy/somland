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
