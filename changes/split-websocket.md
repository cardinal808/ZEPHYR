### Code: websocket commands split per screen
- `websocket_api.py` (2,260 lines) is split per screen without a change in behaviour: `ws_now.py` (Now and plan), `ws_sets.py`, `ws_settings.py` (settings, price sources, aircos, curtailing), `ws_views.py` (events, savings, plan against reality, Power, house picture), `ws_tools.py` (appliances, measurements, cost export) and `ws_common.py`. `websocket_api.py` registers the commands and keeps the names other modules import (audit §4).
- No change in behaviour.
