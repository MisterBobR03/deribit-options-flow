# Deribit Options Flow

Tooling to read the options **block-trade flow** on Deribit (BTC / ETH) and turn it into a view
of where large players are positioning. It pulls trades from the public Deribit API, isolates
block trades, and visualizes the net call/put flow by strike and maturity — the kind of signal
used to spot institutional structures (call spreads, put spreads, iron condors, butterflies)
early and gauge market positioning.

## What it does

- **`option_flows.py`** — a `HeatMap` class that paginates the Deribit trade history in 24h chunks,
  parses each `instrument_name` into (underlying, maturity, strike, type), signs each trade by
  direction, keeps only block trades, and renders two side-by-side heatmaps (calls / puts) of net
  contracts per strike x maturity, with the current index price marked.
- **`block_trades_heatmap.ipynb`** — usage and analysis: daily flow heatmap, grouping of block
  trades by `combo_id` to reconstruct multi-leg strategies, and a combined chart overlaying the
  **cumulative net options positioning** (by strike) on the BTC price over time.

## Structure

```
.
├─ option_flows.py                # HeatMap class + data fetch (public Deribit API)
└─ block_trades_heatmap.ipynb     # daily flow heatmap, strategy grouping, price overlay
```

## Running

```
pip install -r requirements.txt
```

```python
from option_flows import HeatMap
HeatMap(asset='BTC', lookback_hours=24).plot_data()
```

The raw trade history can be cached to CSV for longer look-backs (see the notebook); that cache is
regenerated from the API and is not versioned here.

## Note

Personal research project. Uses only the public Deribit market-data API. Not investment advice.
