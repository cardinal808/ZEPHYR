### ZEPHYR-mix: a combination of the price forecasts, measured next to them

Each morning ZEPHYR blends the day's runs of jeroen.nl, DynTarNL and EpexPredictor: per source and day ahead its fixed offset from earlier days is taken off, and the sources are weighted by their past errors (near equal while there is little history). The blend is measured in the comparison like a source and shows as *ZEPHYR-mix* in Diagnose → price forecast. The planner does not use it yet; after about two weeks the figures show whether it is better.
