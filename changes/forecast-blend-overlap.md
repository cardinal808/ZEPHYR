### ZEPHYR-mix: no double counting of overlapping forecasts, and a jeroen.nl + DynTarNL variant

DynTarNL already uses EpexPredictor, so their errors partly overlap and EpexPredictor counted twice in the mix. The mix now weights the sources by how their past errors move together: a source that only repeats another gets (almost) no weight. Next to it ZEPHYR measures a second mix of jeroen.nl and DynTarNL only, shown as its own column in Diagnose → price forecast, to see which is better.
